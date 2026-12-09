"""Who is acting, for which business and branch.

M1 runs on the owner's machine, so exactly one local owner context exists. The
context object is still the only place a business id may come from: routes and
use-cases take it from here, never from a request body or query string. M2 adds
login, roles and branches without changing this contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Read permissions exist now; write permissions arrive with M2/M3.
READ_PERMISSIONS = frozenset(
    {
        "catalogue.read",
        "orders.read",
        "customers.read",
        "reports.read",
    }
)


@dataclass(frozen=True)
class ActorContext:
    business_id: int
    business_name: str
    business_type: str = "retailer"
    user_id: int | None = None
    branch_id: int | None = None
    role: str = "owner"
    actor: str = "owner"
    permissions: frozenset[str] = field(default=READ_PERMISSIONS)

    def require(self, permission: str) -> None:
        from application.errors import Forbidden

        if permission not in self.permissions:
            raise Forbidden(
                f"Your role does not allow {permission}.",
                details={"permission": permission, "role": self.role},
            )


def system_context(business: dict) -> ActorContext:
    """The local owner context (tests and the seeded bootstrap)."""
    from auth.permissions import permissions_for

    return ActorContext(
        business_id=int(business["id"]),
        business_name=str(business["name"]),
        business_type=str(business.get("type") or "retailer"),
        role="owner",
        actor="owner",
        permissions=permissions_for("owner"),
    )
