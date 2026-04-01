"""Tenant isolation middleware.

Ensures all agent operations are scoped to a single tenant.
No data can leak between tenants — this is critical for HIPAA.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

# Context variable holding the current tenant for the request lifecycle
_current_tenant: ContextVar[str] = ContextVar("current_tenant", default="")


@dataclass(frozen=True)
class TenantContext:
    """Immutable tenant context for a single request."""
    tenant_id: str
    user_id: str
    org_name: str
    permissions: frozenset[str] = frozenset()

    def has_permission(self, perm: str) -> bool:
        return perm in self.permissions


def set_tenant(tenant_id: str) -> None:
    """Set the current tenant for this async context."""
    _current_tenant.set(tenant_id)


def get_tenant() -> str:
    """Get the current tenant. Raises if not set."""
    tenant_id = _current_tenant.get()
    if not tenant_id:
        raise RuntimeError("Tenant context not set — ensure middleware is configured")
    return tenant_id


def require_tenant(tenant_id: str) -> None:
    """Assert that the current operation matches the expected tenant."""
    current = get_tenant()
    if current != tenant_id:
        raise PermissionError(
            f"Tenant mismatch: operation for '{tenant_id}' but context is '{current}'"
        )
