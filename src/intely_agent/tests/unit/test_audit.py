"""Unit tests for audit logging."""

from __future__ import annotations

import pytest

from src.intely_agent.security.audit import AuditLogger


@pytest.fixture
def audit() -> AuditLogger:
    return AuditLogger(tenant_id="test-tenant")


class TestAuditLogger:
    @pytest.mark.asyncio
    async def test_log_event_returns_record(self, audit: AuditLogger) -> None:
        record = await audit.log_event(
            event_type="test",
            agent="test_agent",
            action="test action",
        )
        assert record["tenant_id"] == "test-tenant"
        assert record["event_type"] == "test"
        assert record["id"]  # UUID generated

    @pytest.mark.asyncio
    async def test_log_llm_call(self, audit: AuditLogger) -> None:
        record = await audit.log_llm_call(
            agent="mapping",
            model="claude-sonnet-4-20250514",
            prompt_summary="Map PID to Patient",
            tokens_used=500,
        )
        assert record["details"]["model"] == "claude-sonnet-4-20250514"
        assert record["details"]["tokens_used"] == 500

    @pytest.mark.asyncio
    async def test_log_approval(self, audit: AuditLogger) -> None:
        record = await audit.log_approval(
            agent="orchestrator",
            status="approved",
            user_id="user-123",
            reason="Looks good",
        )
        assert record["details"]["status"] == "approved"
        assert record["user_id"] == "user-123"

    @pytest.mark.asyncio
    async def test_phi_flag(self, audit: AuditLogger) -> None:
        record = await audit.log_event(
            event_type="phi_access",
            agent="mapping",
            action="Mapped PHI fields",
            phi_accessed=True,
        )
        assert record["phi_accessed"] is True
