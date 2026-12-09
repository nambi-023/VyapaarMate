"""VyapaarMate API v1 — HTTP boundary only.

Every route reads through `application/` and the repositories. The API computes no
prices, stock or credit. It adds transport concerns: typed contracts, one error
shape, a trace id and a read-only guarantee until authentication lands.
"""

from __future__ import annotations

import logging
import re
import uuid

from pathlib import Path

import mimetypes

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.routes import router
from application.errors import AppError
import config

logger = logging.getLogger("vyapaarmate.api")

_TRACE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

app = FastAPI(
    title="VyapaarMate API",
    version=config.API_VERSION,
    description=(
        "Authenticated v1 of the VyapaarMate order desk. Business routes require a "
        "session cookie, writes also need X-CSRF-Token and Idempotency-Key. The "
        "server binds 127.0.0.1 only. The installable client is at /app/."
    ),
    docs_url="/docs",
    redoc_url=None,
)


def _trace_id(request: Request) -> str:
    supplied = request.headers.get("X-Trace-ID") or ""
    if _TRACE.fullmatch(supplied):
        return supplied
    return uuid.uuid4().hex[:16]


def _error(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
                "trace_id": getattr(request.state, "trace_id", ""),
            }
        },
    )


@app.middleware("http")
async def trace_and_headers(request: Request, call_next):
    request.state.trace_id = _trace_id(request)
    response = await call_next(request)
    response.headers["X-Trace-ID"] = request.state.trace_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    # API answers are never cached. The app shell may be revalidated, and the
    # service worker must always be fresh: a stale worker cannot be updated.
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return _error(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    fields = [
        {
            "loc": ".".join(str(part) for part in error.get("loc", [])),
            "message": str(error.get("msg", "")),
            "type": str(error.get("type", "")),
        }
        for error in exc.errors()
    ]
    return _error(
        request,
        status_code=422,
        code="invalid_request",
        message="Check the request fields and try again.",
        details={"fields": fields},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    if exc.status_code == 404:
        code, message = "not_found", "That endpoint or record does not exist."
    elif exc.status_code == 405:
        code, message = "method_not_allowed", "That method is not allowed on this endpoint."
    else:
        code, message = "http_error", str(exc.detail)
    return _error(request, status_code=exc.status_code, code=code, message=message)


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error trace_id=%s", request.state.trace_id)
    return _error(
        request,
        status_code=500,
        code="internal_error",
        message="The server could not complete the request. Quote the trace id.",
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Conservative headers for a same-origin app that serves its own shell.

    The CSP allows the inline styles the shell already uses and the SVG sprite;
    it blocks third-party scripts, frames and any request to another origin. No
    CDN or analytics is loaded, so a strict policy costs nothing.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; font-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    )
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    return response


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/app/")


app.include_router(router)

# The PWA is plain static files. It calls the same /api/v1 under its own origin,
# so the session cookie and the CSRF header work without CORS.
WEB_DIR = Path(config.BASE_DIR) / "web"
# Windows can map .woff2 to text/plain in the registry, which breaks @font-face.
mimetypes.add_type("font/woff2", ".woff2")
if WEB_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")
