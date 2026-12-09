"""Login, sessions and business membership.

One session row is the server-side record of a sign-in. The browser holds a random
token; the database holds only its sha256. Every later request resolves the token
to a user, a business, a role and a fresh permission set, so a revoked session or
a changed membership takes effect on the next request.

No password, token or hash is ever written to the audit log.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from application.context import ActorContext
from application.errors import Conflict, Forbidden, InvalidInput, Unauthorized
from auth.passwords import (
    PasswordError,
    hash_password,
    validate_new_password,
    verify_password,
)
from auth.permissions import UnknownRole, permissions_for
from database import repositories

SESSION_HOURS = 12
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+$")
GENERIC_LOGIN_ERROR = "Email or password is not correct."


@dataclass(frozen=True)
class SessionContext:
    ctx: ActorContext
    csrf_token: str
    token_hash: str
    expires_at: str
    email: str
    name: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def token_hash(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def _clean_email(email: str) -> str:
    value = (email or "").strip().lower()
    if not EMAIL_RE.fullmatch(value):
        raise InvalidInput(
            "Enter a valid email address.", details={"field": "email"}
        )
    return value


def setup_required(conn: sqlite3.Connection) -> bool:
    """True while no active user has a password."""
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM users WHERE password_hash IS NOT NULL AND is_active = 1"
    ).fetchone()
    return int(row["c"] or 0) == 0


def _membership_view(row: dict) -> dict:
    return {
        "business_id": int(row["business_id"]),
        "name": str(row["business_name"]),
        "type": str(row["business_type"]),
        "role": str(row["role"]),
        "branch_id": row["branch_id"],
        "is_default": bool(row["is_default"]),
    }


def _login_result(
    *, token: str, csrf: str, expires_at: str, user: dict, membership: dict, memberships: list[dict]
) -> dict:
    try:
        permissions = sorted(permissions_for(membership["role"]))
    except UnknownRole as exc:
        raise Forbidden(
            "This membership has a role this build does not define.",
            code="unknown_role",
        ) from exc
    return {
        "token": token,
        "csrf_token": csrf,
        "expires_at": expires_at,
        "user": {
            "id": int(user["id"]),
            "name": str(user["name"]),
            "email": str(user["email"] or ""),
        },
        "business": _membership_view(membership),
        "memberships": [_membership_view(row) for row in memberships],
        "permissions": permissions,
    }


def login(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    business_id: int | None = None,
) -> dict:
    address = _clean_email(email)
    user = repositories.user_by_email(conn, address)

    # The same message for an unknown email and a wrong password, so this cannot
    # be used to discover which accounts exist.
    if (
        user is None
        or not int(user["is_active"] or 0)
        or not user["password_hash"]
        or not verify_password(password, user["password_hash"])
    ):
        raise Unauthorized(GENERIC_LOGIN_ERROR, code="invalid_credentials")

    memberships = repositories.memberships_for_user(conn, int(user["id"]))
    if not memberships:
        raise Forbidden(
            "This user has no business membership.", code="no_membership"
        )

    membership = None
    if business_id is not None:
        membership = next(
            (row for row in memberships if int(row["business_id"]) == int(business_id)),
            None,
        )
        if membership is None:
            raise Forbidden(
                "You do not have access to that business.", code="wrong_business"
            )
    else:
        membership = next(
            (row for row in memberships if int(row["is_default"] or 0)),
            memberships[0],
        )

    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    created_at = _iso(_now())
    expires_at = _iso(_now() + timedelta(hours=SESSION_HOURS))

    repositories.insert_session(
        conn,
        token_hash=token_hash(token),
        user_id=int(user["id"]),
        business_id=int(membership["business_id"]),
        branch_id=membership["branch_id"],
        csrf_token=csrf,
        created_at=created_at,
        expires_at=expires_at,
    )
    repositories.touch_last_login(conn, int(user["id"]), created_at)
    repositories.record_audit(
        conn,
        business_id=int(membership["business_id"]),
        actor=address,
        action="auth.login",
        entity_type="user",
        entity_id=str(user["id"]),
        details={"role": membership["role"]},
    )
    conn.commit()

    return _login_result(
        token=token,
        csrf=csrf,
        expires_at=expires_at,
        user=user,
        membership=membership,
        memberships=memberships,
    )


def create_owner(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    name: str = "Owner",
) -> dict:
    """First-run setup: give the seeded owner a password and a membership.

    Allowed only while no active user has a password. After that this returns 409,
    so it cannot be used to add a second owner over the network.
    """
    address = _clean_email(email)
    try:
        validate_new_password(password)
        encoded = hash_password(password)
    except PasswordError as exc:
        raise InvalidInput(str(exc), details={"field": "password"}) from exc

    if not setup_required(conn):
        raise Conflict(
            "The owner account is already set up. Sign in instead.",
            code="setup_done",
        )

    business = repositories.first_business(conn)
    if business is None:
        raise Conflict("No business is set up yet.", code="no_business")

    owner = repositories.owner_user_for_business(conn, int(business["id"]))
    display_name = (name or "Owner").strip() or "Owner"
    if owner is None:
        user_id = repositories.create_user(
            conn,
            business_id=int(business["id"]),
            name=display_name,
            role="owner",
            email=address,
            password_hash=encoded,
        )
    else:
        user_id = int(owner["id"])
        repositories.set_user_credentials(
            conn,
            user_id,
            email=address,
            password_hash=encoded,
            name=display_name,
        )

    repositories.ensure_membership(
        conn,
        user_id=user_id,
        business_id=int(business["id"]),
        role="owner",
        is_default=True,
    )
    repositories.record_audit(
        conn,
        business_id=int(business["id"]),
        actor=address,
        action="auth.owner_created",
        entity_type="user",
        entity_id=str(user_id),
        details={"name": display_name},
    )
    conn.commit()

    return login(conn, email=address, password=password)


def resolve(conn: sqlite3.Connection, token: str | None) -> SessionContext | None:
    if not token:
        return None
    row = repositories.session_by_token_hash(conn, token_hash(token))
    if row is None or row["revoked_at"]:
        return None
    if str(row["expires_at"]) <= _iso(_now()):
        return None

    user = repositories.user_by_id(conn, int(row["user_id"]))
    if user is None or not int(user["is_active"] or 0):
        return None

    # The current membership, not the role copied into the session, decides.
    membership = repositories.membership_for(
        conn, int(user["id"]), int(row["business_id"])
    )
    if membership is None:
        return None
    try:
        permissions = permissions_for(membership["role"])
    except UnknownRole:
        return None

    ctx = ActorContext(
        business_id=int(membership["business_id"]),
        business_name=str(membership["business_name"]),
        business_type=str(membership["business_type"]),
        user_id=int(user["id"]),
        branch_id=membership["branch_id"],
        role=str(membership["role"]),
        actor=str(user["email"] or user["name"]),
        permissions=permissions,
    )
    return SessionContext(
        ctx=ctx,
        csrf_token=str(row["csrf_token"]),
        token_hash=str(row["token_hash"]),
        expires_at=str(row["expires_at"]),
        email=str(user["email"] or ""),
        name=str(user["name"]),
    )


def logout(conn: sqlite3.Connection, token: str | None) -> None:
    if token:
        logout_digest(conn, token_hash(token))


def logout_digest(conn: sqlite3.Connection, digest: str) -> None:
    """Revoke by the stored hash, for callers that already resolved a session."""
    row = repositories.session_by_token_hash(conn, digest)
    repositories.revoke_session(conn, digest, _iso(_now()))
    if row is not None:
        repositories.record_audit(
            conn,
            business_id=int(row["business_id"]),
            actor=str(row["user_id"]),
            action="auth.logout",
            entity_type="user",
            entity_id=str(row["user_id"]),
            details={},
        )
    conn.commit()


def logout_all(conn: sqlite3.Connection, user_id: int) -> int:
    count = repositories.revoke_user_sessions(conn, int(user_id), _iso(_now()))
    repositories.record_audit(
        conn,
        business_id=None,
        actor=str(user_id),
        action="auth.logout_all",
        entity_type="user",
        entity_id=str(user_id),
        details={"sessions_revoked": count},
    )
    conn.commit()
    return count


def memberships(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    return [
        _membership_view(row)
        for row in repositories.memberships_for_user(conn, int(user_id))
    ]
