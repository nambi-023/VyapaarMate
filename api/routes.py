"""API v1 routes.

Business routes always require a session; `/health` and `/capabilities` stay
public. Only the auth routes change state, and logout additionally requires the
CSRF header issued at login.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, Request, Response

from api import idempotency
from auth import limits as login_limits
from api.deps import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    get_conn,
    get_context,
    get_session,
    get_write_context,
    require_csrf,
)
from api.schemas import (
    ApprovalResult,
    AuthStatus,
    Capabilities,
    CreateDeliveryRequest,
    CreateReturnRequest,
    Customer,
    Delivery,
    DeliveryListRow,
    DeliveryStatusRequest,
    DeliverySummary,
    Health,
    LoginRequest,
    NoteRequest,
    Order,
    PaymentRequest,
    PaymentResult,
    PrepareOrderRequest,
    Product,
    ReportSummary,
    ReturnListRow,
    ReturnRecord,
    SalesRow,
    SessionResponse,
    SetupRequest,
    StockMovement,
    StockMovementRequest,
    StockResult,
)
from application import capabilities as capability_use_cases
from application import catalogue as catalogue_use_cases
from application import customers as customer_use_cases
from application import inventory as inventory_use_cases
from application import orders as order_use_cases
from application import delivery as delivery_use_cases
from application import payments as payment_use_cases
from application import reports as report_use_cases
from application import returns as return_use_cases
from application.context import ActorContext
from application.errors import Conflict
from auth import service as auth_service
from auth.service import SessionContext
import config

router = APIRouter(prefix="/api/v1")


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        # Off for local HTTP. Set VM_SECURE_COOKIES=1 behind TLS (M9).
        secure=config.secure_cookies(),
        path="/",
    )


def _session_payload(result: dict) -> dict:
    return {
        "user": result["user"],
        "business": result["business"],
        "memberships": result["memberships"],
        "permissions": result["permissions"],
        "csrf_token": result["csrf_token"],
        "expires_at": result["expires_at"],
    }


@router.get("/health", response_model=Health, tags=["meta"])
def health(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    conn.execute("SELECT 1").fetchone()
    # Read-only: health must not seed or write on a public GET.
    from database import repositories

    business = repositories.first_business(conn)
    return {
        "status": "ok",
        "api_version": config.API_VERSION,
        "database": getattr(conn, "backend", "sqlite"),
        "mode": "authenticated",
        "business": str(business["name"]) if business else "",
    }


@router.get("/capabilities", response_model=Capabilities, tags=["meta"])
def capabilities() -> dict:
    return capability_use_cases.describe()


@router.get("/auth/status", response_model=AuthStatus, tags=["auth"])
def auth_status(
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    """Public: does the first-run setup still need a password?"""
    session = auth_service.resolve(conn, request.cookies.get(SESSION_COOKIE))
    return {
        "setup_required": auth_service.setup_required(conn),
        "authenticated": session is not None,
    }


@router.post(
    "/auth/setup", response_model=SessionResponse, status_code=201, tags=["auth"]
)
def setup(
    body: SetupRequest,
    response: Response,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    result = auth_service.create_owner(
        conn, email=body.email, password=body.password, name=body.name
    )
    _set_cookie(response, result["token"])
    return _session_payload(result)


@router.post("/auth/login", response_model=SessionResponse, tags=["auth"])
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    from application.errors import RateLimited, Unauthorized

    ip = request.client.host if request.client else "unknown"
    wait = login_limits.retry_after(ip, body.email)
    if wait:
        raise RateLimited(
            f"Too many wrong passwords. Try again in {wait} seconds.",
            details={"retry_after": wait},
        )
    try:
        result = auth_service.login(
            conn,
            email=body.email,
            password=body.password,
            business_id=body.business_id,
        )
    except Unauthorized:
        login_limits.record_failure(ip, body.email)
        raise
    login_limits.clear(ip, body.email)
    _set_cookie(response, result["token"])
    return _session_payload(result)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(
    response: Response,
    session: SessionContext = Depends(require_csrf),
    conn: sqlite3.Connection = Depends(get_conn),
) -> Response:
    auth_service.logout_digest(conn, session.token_hash)
    response.status_code = 204
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me", response_model=SessionResponse, tags=["auth"])
def me(
    session: SessionContext = Depends(get_session),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    ctx = session.ctx
    members = auth_service.memberships(conn, int(ctx.user_id or 0))
    current = next(
        (row for row in members if row["business_id"] == ctx.business_id),
        None,
    )
    if current is None:
        # The membership disappeared between resolve and this query.
        from application.errors import Unauthorized

        raise Unauthorized("Sign in to continue.", code="not_signed_in")
    return {
        "user": {
            "id": int(ctx.user_id or 0),
            "name": session.name,
            "email": session.email,
        },
        "business": current,
        "memberships": members,
        "permissions": sorted(ctx.permissions),
        "csrf_token": session.csrf_token,
        "expires_at": session.expires_at,
    }


@router.post("/orders", response_model=Order, status_code=201, tags=["orders"])
def create_order(
    request: Request,
    body: PrepareOrderRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    def action() -> dict:
        lines = [line.model_dump() for line in body.items] if body.items else None
        # Settled lines may arrive without a message. The guard still needs real
        # text, so derive one from the lines exactly as the desk does.
        text = body.text
        if not text.strip() and lines:
            text = ", ".join(
                line.get("product_phrase") or line.get("raw") or ""
                for line in lines
            )
        prepared = order_use_cases.prepare_order_for(
            conn,
            ctx,
            text,
            customer_key=body.customer_key,
            assumed_quantity=body.assumed_quantity,
            items=lines,
            input_type="api",
            language=body.language,
        )
        order_id = prepared.get("db_order_id")
        if not order_id:
            raise Conflict("The draft was not stored.", code="not_persisted")
        return order_use_cases.get_order(conn, ctx, int(order_id))

    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump(),
        status_code=201,
        action=action,
    )


@router.post(
    "/orders/{order_id}/approve", response_model=ApprovalResult, tags=["orders"]
)
def approve_order(
    order_id: int,
    request: Request,
    body: NoteRequest | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    key = f"api-{idempotency.header_key(request)}"
    note = body.note if body else None

    def action() -> dict:
        return order_use_cases.approve_order(
            conn, ctx, order_id, note=note, idempotency_key=key
        )

    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump() if body else {},
        status_code=200,
        action=action,
    )


@router.post(
    "/orders/{order_id}/reject", response_model=ApprovalResult, tags=["orders"]
)
def reject_order(
    order_id: int,
    request: Request,
    body: NoteRequest | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    note = body.note if body else None

    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump() if body else {},
        status_code=200,
        action=lambda: order_use_cases.reject_order(
            conn, ctx, order_id, note=note
        ),
    )


@router.post(
    "/orders/{order_id}/cancel", response_model=ApprovalResult, tags=["orders"]
)
def cancel_order(
    order_id: int,
    request: Request,
    body: NoteRequest | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    note = body.note if body else None

    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump() if body else {},
        status_code=200,
        action=lambda: order_use_cases.cancel_order(
            conn, ctx, order_id, note=note
        ),
    )


@router.post(
    "/customers/{key}/payments",
    response_model=PaymentResult,
    status_code=201,
    tags=["customers"],
)
def record_payment(
    key: str,
    request: Request,
    body: PaymentRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump(),
        status_code=201,
        action=lambda: payment_use_cases.record_customer_payment(
            conn,
            ctx,
            key,
            body.amount_paise,
            method=body.method,
            reference=body.reference,
        ),
    )


@router.post(
    "/stock/movements",
    response_model=StockResult,
    status_code=201,
    tags=["catalogue"],
)
def record_stock_movement(
    request: Request,
    body: StockMovementRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump(),
        status_code=201,
        action=lambda: inventory_use_cases.record_stock_movement(
            conn, ctx, body.sku, body.delta, reason=body.reason, note=body.note
        ),
    )


@router.get("/products", response_model=list[Product], tags=["catalogue"])
def list_products(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return catalogue_use_cases.list_products(conn, ctx)


@router.get("/products/{sku}", response_model=Product, tags=["catalogue"])
def get_product(
    sku: str,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return catalogue_use_cases.get_product(conn, ctx, sku)


@router.get(
    "/stock/movements", response_model=list[StockMovement], tags=["catalogue"]
)
def stock_movements(
    limit: int = Query(25, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return catalogue_use_cases.stock_movements(conn, ctx, limit=limit)


@router.get("/customers", response_model=list[Customer], tags=["customers"])
def list_customers(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return customer_use_cases.list_customers(conn, ctx)


@router.get("/customers/{key}", response_model=Customer, tags=["customers"])
def get_customer(
    key: str,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return customer_use_cases.get_customer(conn, ctx, key)


@router.get("/orders", response_model=list[Order], tags=["orders"])
def list_orders(
    status: str | None = Query(None, description="Canonical or legacy status name"),
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return order_use_cases.list_orders(conn, ctx, status=status, limit=limit)


@router.get("/orders/{order_id}", response_model=Order, tags=["orders"])
def get_order(
    order_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return order_use_cases.get_order(conn, ctx, order_id)


@router.get("/reports/sales", response_model=list[SalesRow], tags=["reports"])
def report_sales(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return report_use_cases.sales_rows(conn, ctx)


@router.get("/reports/summary", response_model=ReportSummary, tags=["reports"])
def report_summary(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return report_use_cases.summary(conn, ctx)


@router.get(
    "/reports/sales.csv",
    response_class=Response,
    tags=["reports"],
    responses={200: {"content": {"text/csv": {}}}},
)
def sales_csv(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> Response:
    body = report_use_cases.sales_csv(conn, ctx)
    return Response(
        content=body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="vyapaarmate-sales.csv"'},
    )


@router.get(
    "/reports/orders.csv",
    response_class=Response,
    tags=["reports"],
    responses={200: {"content": {"text/csv": {}}}},
)
def orders_csv(
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> Response:
    rows = order_use_cases.list_orders(conn, ctx, limit=200)
    body = report_use_cases.orders_csv(conn, ctx, rows)
    return Response(
        content=body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="vyapaarmate-orders.csv"'},
    )


# ---------------------------------------------------------- delivery and returns


@router.post(
    "/orders/{order_id}/deliveries",
    response_model=Delivery,
    status_code=201,
    tags=["delivery"],
)
def create_delivery(
    order_id: int,
    request: Request,
    body: CreateDeliveryRequest | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    payload = body.model_dump() if body else {}
    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=payload,
        status_code=201,
        action=lambda: delivery_use_cases.create_delivery(
            conn,
            ctx,
            order_id,
            courier=payload.get("courier"),
            route=payload.get("route"),
            tracking_no=payload.get("tracking_no"),
            cod_amount_paise=payload.get("cod_amount_paise", 0),
            lines=payload.get("lines"),
            note=payload.get("note"),
        ),
    )


@router.get("/deliveries", response_model=list[DeliveryListRow], tags=["delivery"])
def list_deliveries(
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return delivery_use_cases.list_deliveries(conn, ctx, limit=limit)


@router.get("/deliveries/{delivery_id}", response_model=Delivery, tags=["delivery"])
def get_delivery(
    delivery_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return delivery_use_cases.get_delivery(conn, ctx, delivery_id)


@router.post(
    "/deliveries/{delivery_id}/status",
    response_model=Delivery,
    tags=["delivery"],
)
def update_delivery_status(
    delivery_id: int,
    request: Request,
    body: DeliveryStatusRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump(),
        status_code=200,
        action=lambda: delivery_use_cases.update_delivery(
            conn,
            ctx,
            delivery_id,
            body.status,
            pod_name=body.pod_name,
            pod_note=body.pod_note,
            cod_collected_paise=body.cod_collected_paise,
            note=body.note,
        ),
    )


@router.get(
    "/orders/{order_id}/delivery-summary",
    response_model=DeliverySummary,
    tags=["delivery"],
)
def delivery_summary(
    order_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return delivery_use_cases.delivery_summary(conn, ctx, order_id)


@router.post(
    "/orders/{order_id}/returns",
    response_model=ReturnRecord,
    status_code=201,
    tags=["returns"],
)
def create_return(
    order_id: int,
    request: Request,
    body: CreateReturnRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_write_context),
):
    return idempotency.run(
        request=request,
        conn=conn,
        ctx=ctx,
        payload=body.model_dump(),
        status_code=201,
        action=lambda: return_use_cases.record_return(
            conn,
            ctx,
            order_id,
            [line.model_dump() for line in body.lines],
            reason=body.reason,
            refund_method=body.refund_method,
            refund_paise=body.refund_paise,
            replacement_sku=body.replacement_sku,
            replacement_qty=body.replacement_qty,
            note=body.note,
        ),
    )


@router.get("/returns", response_model=list[ReturnListRow], tags=["returns"])
def list_returns(
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> list[dict]:
    return return_use_cases.list_returns(conn, ctx, limit=limit)


@router.get("/returns/{return_id}", response_model=ReturnRecord, tags=["returns"])
def get_return(
    return_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ctx: ActorContext = Depends(get_context),
) -> dict:
    return return_use_cases.get_return(conn, ctx, return_id)
