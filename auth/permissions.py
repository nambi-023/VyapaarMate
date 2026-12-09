"""Role to permission matrix.

The server checks these. A hidden button is not a permission check. Unknown roles
grant nothing, because `permissions_for` raises instead of guessing.
"""

from __future__ import annotations

ALL_PERMISSIONS = frozenset(
    {
        "catalogue.read",
        "orders.read",
        "orders.write",
        "orders.approve",
        "stock.write",
        "returns.write",
        "delivery.write",
        "customers.read",
        "customers.write",
        "payments.write",
        "reports.read",
        "reports.export",
        "settings.write",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "owner": ALL_PERMISSIONS,
    "manager": ALL_PERMISSIONS - {"settings.write"},
    "operator": frozenset(
        {
            "catalogue.read",
            "orders.read",
            "orders.write",
            "customers.read",
            "customers.write",
            "returns.write",
            "delivery.write",
        }
    ),
    "warehouse": frozenset(
        {
            "catalogue.read",
            "orders.read",
            "stock.write",
            "returns.write",
            "delivery.write",
        }
    ),
    "salesperson": frozenset(
        {
            "catalogue.read",
            "orders.read",
            "orders.write",
            "customers.read",
            "customers.write",
            "payments.write",
            "returns.write",
        }
    ),
    "delivery": frozenset({"orders.read", "delivery.write"}),
    "accountant": frozenset(
        {
            "orders.read",
            "customers.read",
            "payments.write",
            "reports.read",
            "reports.export",
        }
    ),
}

ROLES = tuple(ROLE_PERMISSIONS)


class UnknownRole(ValueError):
    """A membership names a role that this build does not define."""


def permissions_for(role: str) -> frozenset[str]:
    try:
        return ROLE_PERMISSIONS[role]
    except KeyError as exc:
        raise UnknownRole(f"Unknown role: {role}") from exc
