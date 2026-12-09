"""Typed HTTP contracts for API v1.

Money is always integer paise (`*_paise`). Timestamps are the UTC ISO-8601 strings
the database stores. Response models forbid extra fields, so a serializer mistake
fails a test instead of leaking an internal column.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------- identity


class SetupRequest(_Strict):
    name: str = "Owner"
    email: str
    password: str


class LoginRequest(_Strict):
    email: str
    password: str
    business_id: int | None = None


class UserRef(_Strict):
    id: int
    name: str
    email: str


class Membership(_Strict):
    business_id: int
    name: str
    type: str
    role: str
    branch_id: int | None = None
    is_default: bool = False


class AuthStatus(_Strict):
    setup_required: bool
    authenticated: bool


class SessionResponse(_Strict):
    user: UserRef
    business: Membership
    memberships: list[Membership]
    permissions: list[str]
    csrf_token: str
    expires_at: str


# ---------------------------------------------------------------------- business


class Product(_Strict):
    sku: str
    name: str
    brand: str | None = None
    pack_size: str | None = None
    unit: str | None = None
    price_paise: int = Field(ge=0)
    stock_qty: int
    reorder_level: int | None = None


class StockMovement(_Strict):
    id: int
    created_at: str
    sku: str
    product_name: str
    delta: int
    balance_after: int
    reason: str
    order_id: int | None = None
    actor: str | None = None
    note: str | None = None


class Customer(_Strict):
    key: str
    name: str
    language: str | None = None
    credit_limit_paise: int = Field(ge=0)
    unpaid_paise: int
    available_credit_paise: int


class CustomerRef(_Strict):
    key: str
    name: str


class OrderItem(_Strict):
    id: int
    product_id: str | None = None
    raw_name: str
    requested_qty: int
    approved_qty: int | None = None
    unit_price_paise: int | None = None
    line_total_paise: int | None = None
    match_score: float | None = None
    match_label: str | None = None
    status: str | None = None


class Order(_Strict):
    id: int
    status: str
    created_at: str
    customer: CustomerRef | None = None
    total_paise: int | None = None
    raw_message: str
    language: str | None = None
    input_type: str = "text"
    approved_by: str | None = None
    hold_reason: str | None = None
    items: list[OrderItem]


class SalesRow(_Strict):
    sku: str
    product: str
    units: int
    revenue_paise: int


class ReportSummary(_Strict):
    revenue_paise: int
    completed_orders: int
    units_sold: int
    stock_value_paise: int
    credit_outstanding_paise: int
    orders_total: int
    orders_pending_approval: int
    orders_on_hold: int


class PrepareLine(_Strict):
    raw: str
    product_phrase: str | None = None
    quantity: int = Field(default=1, ge=1)


class PrepareOrderRequest(_Strict):
    text: str = ""
    customer_key: str | None = None
    assumed_quantity: int = Field(default=1, ge=1)
    language: str | None = None
    items: list[PrepareLine] | None = None


class NoteRequest(_Strict):
    note: str | None = None


class PaymentRequest(_Strict):
    amount_paise: int = Field(gt=0)
    method: str = "cash"
    reference: str | None = None


class PaymentResult(_Strict):
    payment_id: int
    customer: str
    amount_paise: int
    balance_after_paise: int


class StockMovementRequest(_Strict):
    sku: str
    delta: int
    reason: str
    note: str | None = None


class StockResult(_Strict):
    sku: str
    name: str
    delta: int
    stock: int


class VerificationResult(_Strict):
    ok: bool
    order_id: int
    status: str
    stock_after: dict[str, int]
    audit_id: int | None = None
    verified: bool
    message: str
    idempotent_replay: bool


class ApprovalResult(_Strict):
    verification: VerificationResult
    order: Order


# ---------------------------------------------------------- delivery and returns


class DeliveryItem(_Strict):
    order_item_id: int
    sku: str | None = None
    product_name: str | None = None
    quantity: int


class DeliveryEvent(_Strict):
    status: str
    note: str | None = None
    actor: str | None = None
    created_at: str


class Delivery(_Strict):
    id: int
    order_id: int
    status: str
    courier: str | None = None
    route: str | None = None
    tracking_no: str | None = None
    pod_name: str | None = None
    pod_note: str | None = None
    cod_amount_paise: int = 0
    cod_collected_paise: int = 0
    cod_collected_at: str | None = None
    dispatched_at: str | None = None
    delivered_at: str | None = None
    failed_at: str | None = None
    created_by: str | None = None
    created_at: str
    updated_at: str
    order_status: str | None = None
    order_total_paise: int | None = None
    items: list[DeliveryItem]
    events: list[DeliveryEvent]


class DeliveryListRow(_Strict):
    id: int
    order_id: int
    status: str
    courier: str | None = None
    route: str | None = None
    pod_name: str | None = None
    cod_amount_paise: int = 0
    cod_collected_paise: int = 0
    delivered_at: str | None = None
    created_at: str


class DeliverySummaryLine(_Strict):
    order_item_id: int
    sku: str | None = None
    product_name: str
    ordered_qty: int
    delivered_qty: int
    dispatched_qty: int
    returned_qty: int
    remaining_qty: int


class DeliverySummary(_Strict):
    order_id: int
    order_status: str
    lines: list[DeliverySummaryLine]
    has_backorder: bool


class CreateDeliveryLine(_Strict):
    order_item_id: int
    quantity: int = Field(gt=0)


class CreateDeliveryRequest(_Strict):
    courier: str | None = None
    route: str | None = None
    tracking_no: str | None = None
    cod_amount_paise: int = Field(default=0, ge=0)
    lines: list[CreateDeliveryLine] | None = None
    note: str | None = None


class DeliveryStatusRequest(_Strict):
    status: str
    pod_name: str | None = None
    pod_note: str | None = None
    cod_collected_paise: int | None = Field(default=None, ge=0)
    note: str | None = None


class ReturnItem(_Strict):
    order_item_id: int
    sku: str | None = None
    product_name: str | None = None
    quantity: int
    condition: str
    unit_price_paise: int | None = None
    line_total_paise: int | None = None


class ReturnRecord(_Strict):
    id: int
    order_id: int
    customer_id: int | None = None
    customer_name: str | None = None
    reason: str
    status: str
    refund_method: str
    refund_paise: int = 0
    replacement_sku: str | None = None
    replacement_qty: int = 0
    note: str | None = None
    actor: str | None = None
    created_at: str
    items: list[ReturnItem]


class ReturnListRow(_Strict):
    id: int
    order_id: int
    customer_name: str | None = None
    reason: str
    refund_method: str
    refund_paise: int = 0
    note: str | None = None
    created_at: str


class CreateReturnLine(_Strict):
    order_item_id: int
    quantity: int = Field(gt=0)
    condition: str = "resellable"


class CreateReturnRequest(_Strict):
    lines: list[CreateReturnLine]
    reason: str
    refund_method: str = "none"
    refund_paise: int = Field(default=0, ge=0)
    replacement_sku: str | None = None
    replacement_qty: int = Field(default=0, ge=0)
    note: str | None = None


class ProviderStatus(_Strict):
    available: bool
    engine: str | None = None
    reason: str


class Capabilities(_Strict):
    sie_model: str
    api_version: str
    read_only: bool
    speech: ProviderStatus
    ocr: ProviderStatus


class Health(_Strict):
    status: str
    api_version: str
    database: str
    mode: str
    business: str


class ErrorDetail(_Strict):
    code: str
    message: str
    details: dict = Field(default_factory=dict)
    trace_id: str


class ErrorResponse(_Strict):
    error: ErrorDetail
