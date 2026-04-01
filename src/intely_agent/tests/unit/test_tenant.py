"""Unit tests for tenant isolation."""

from __future__ import annotations

import pytest

from src.intely_agent.security.tenant import get_tenant, require_tenant, set_tenant


class TestTenantIsolation:
    def test_set_and_get_tenant(self) -> None:
        set_tenant("tenant-123")
        assert get_tenant() == "tenant-123"

    def test_require_tenant_matches(self) -> None:
        set_tenant("tenant-123")
        require_tenant("tenant-123")  # should not raise

    def test_require_tenant_mismatch(self) -> None:
        set_tenant("tenant-123")
        with pytest.raises(PermissionError, match="Tenant mismatch"):
            require_tenant("tenant-456")

    def test_get_tenant_not_set(self) -> None:
        set_tenant("")
        with pytest.raises(RuntimeError, match="Tenant context not set"):
            get_tenant()
