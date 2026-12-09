"""Exactly-once HTTP writes, as far as the client can observe.

The client sends `Idempotency-Key`. A row is committed as "in progress" before the
operation starts, so a second request with the same key cannot run it again. On
success the row is completed with the response and its status code. A repeat with
the same method, path and body returns that stored response with
`Idempotent-Replay: true`.

A different request under the same key is a 409, not a silent mix-up. If the
operation fails, the row is removed so a corrected retry can proceed.

Limit: the in-progress row closes the duplicate window for a retry, but a crash
between the domain commit and `idempotency_finish` leaves a row at 0. The client
then gets 409 "in progress" until the row is cleared by an operator. A future
outbox can make this atomic; it is not claimed here.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse

from application.context import ActorContext
from application.errors import Conflict, InvalidInput
from database import repositories

KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")

# One process-wide lock: the API shares one SQLite connection, so two threads must
# not interleave a check, a write and its bookkeeping on that connection.
_WRITE_LOCK = threading.RLock()


def request_hash(method: str, path: str, payload: dict) -> str:
    canonical = json.dumps(
        {"method": method.upper(), "path": path, "body": payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def header_key(request: Request) -> str:
    """The validated key, for a domain call that needs the same idempotency."""
    return _key(request)


def _key(request: Request) -> str:
    key = (request.headers.get("Idempotency-Key") or "").strip()
    if not KEY_RE.fullmatch(key):
        raise InvalidInput(
            "Send an Idempotency-Key header of 8 to 128 letters, digits, dot, "
            "colon, dash or underscore.",
            details={"header": "Idempotency-Key"},
            code="idempotency_key_required",
        )
    return key


def _replay(row: dict) -> JSONResponse:
    if int(row["status_code"]) == 0:
        raise Conflict(
            "A request with this Idempotency-Key is still in progress.",
            code="idempotency_in_progress",
        )
    return JSONResponse(
        status_code=int(row["status_code"]),
        content=json.loads(row["response_json"] or "{}"),
        headers={"Idempotent-Replay": "true"},
    )


def _check(row: dict, digest: str) -> JSONResponse:
    if row["request_hash"] != digest:
        raise Conflict(
            "This Idempotency-Key was already used for a different request.",
            code="idempotency_conflict",
            details={"idempotency_key": row["idempotency_key"]},
        )
    return _replay(row)


def run(
    *,
    request: Request,
    conn: sqlite3.Connection,
    ctx: ActorContext,
    payload: dict,
    status_code: int,
    action,
):
    """Run `action` once for this key, or return the stored response."""
    key = _key(request)
    digest = request_hash(request.method, request.url.path, payload)

    existing = repositories.idempotency_get(conn, ctx.business_id, key)
    if existing is not None:
        return _check(existing, digest)

    with _WRITE_LOCK:
        existing = repositories.idempotency_get(conn, ctx.business_id, key)
        if existing is not None:
            return _check(existing, digest)

        try:
            repositories.idempotency_begin(
                conn,
                business_id=ctx.business_id,
                user_id=ctx.user_id,
                key=key,
                request_hash=digest,
                method=request.method,
                path=request.url.path,
                created_at=repositories.now_iso(),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            existing = repositories.idempotency_get(conn, ctx.business_id, key)
            if existing is None:
                raise
            return _check(existing, digest)

        try:
            result = action()
        except Exception:
            repositories.idempotency_delete(conn, ctx.business_id, key)
            conn.commit()
            raise

        repositories.idempotency_finish(
            conn,
            ctx.business_id,
            key,
            status_code,
            json.dumps(result, ensure_ascii=False, sort_keys=True, default=str),
        )
        conn.commit()
        return result


def new_key() -> str:
    """A key a client can use for one logical attempt."""
    return f"ui-{uuid.uuid4().hex}"
