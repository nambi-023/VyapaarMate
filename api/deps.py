"""Request dependencies: one connection, one signed-in session, one CSRF check.

`get_session` is the only place a request turns a cookie into an identity.
`get_context` hands the business-scoped context to the use-cases. No route reads a
business id from the client.
"""

from __future__ import annotations

import hmac
import sqlite3
import threading

from fastapi import Depends, Request

from application.context import ActorContext
from application.errors import Forbidden, Unauthorized
from auth import service as auth_service
from auth.service import SessionContext
from database.connection import get_connection

SESSION_COOKIE = "vm_session"
SESSION_MAX_AGE = auth_service.SESSION_HOURS * 3600
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


# The API shares one SQLite connection across request threads (check_same_thread
# is off). Concurrent statements on one connection can interleave a rollback with
# another request's read, which showed up as a spurious 401 when the PWA loaded
# six reads at once. One re-entrant lock per request serializes database access,
# which is the honest limit of a single-file database. A connection pool or
# PostgreSQL removes this limit later; it is not hidden.
# A plain Lock, not an RLock: FastAPI may enter and exit a sync generator
# dependency in different worker threads, and an RLock cannot be released by a
# thread that did not acquire it. A plain Lock can.
_CONN_LOCK = threading.Lock()


def get_conn():
    _CONN_LOCK.acquire()
    try:
        yield get_connection()
    finally:
        _CONN_LOCK.release()


def get_session(
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> SessionContext:
    session = auth_service.resolve(conn, request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise Unauthorized("Sign in to continue.", code="not_signed_in")
    return session


def get_context(session: SessionContext = Depends(get_session)) -> ActorContext:
    return session.ctx


def require_csrf(
    request: Request,
    session: SessionContext = Depends(get_session),
) -> SessionContext:
    if request.method in SAFE_METHODS:
        return session
    supplied = request.headers.get("X-CSRF-Token", "")
    if not hmac.compare_digest(supplied, session.csrf_token):
        raise Forbidden(
            "The CSRF token is missing or wrong. Reload the page and try again.",
            code="csrf_failed",
        )
    return session


def get_write_context(
    session: SessionContext = Depends(require_csrf),
) -> ActorContext:
    """Context for a state-changing route: session plus a matching CSRF token."""
    return session.ctx
