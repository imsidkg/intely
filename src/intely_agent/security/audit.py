"""Audit logging for all agent actions.

Every LLM call, mapping decision, approval, and deployment is logged
with tenant isolation for HIPAA compliance.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import structlog

logger = structlog.get_logger()


class AuditLogger:
    """Append-only audit logger that records every agent action.

    In production this writes to both structured logs (for SIEM)
    and a PostgreSQL audit table (for querying / compliance reports).
    """

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self._log = logger.bind(tenant_id=tenant_id)

    async def log_event(
        self,
        event_type: str,
        agent: str,
        action: str,
        *,
        session_id: str = "",
        user_id: str = "",
        details: dict[str, Any] | None = None,
        phi_accessed: bool = False,
    ) -> dict[str, Any]:
        """Record an auditable event.

        Returns the audit record for inclusion in orchestrator state.
        """
        record = {
            "id": str(uuid.uuid4()),
            "tenant_id": self.tenant_id,
            "session_id": session_id,
            "user_id": user_id,
            "event_type": event_type,
            "agent": agent,
            "action": action,
            "details": details or {},
            "phi_accessed": phi_accessed,
            "timestamp": datetime.utcnow().isoformat(),
        }

        self._log.info(
            "audit_event",
            event_type=event_type,
            agent=agent,
            action=action,
            phi_accessed=phi_accessed,
        )

        # TODO: In production, also INSERT INTO audit_log table
        # await self._persist_to_db(record)

        return record

    async def log_llm_call(
        self,
        agent: str,
        model: str,
        prompt_summary: str,
        *,
        session_id: str = "",
        tokens_used: int = 0,
    ) -> dict[str, Any]:
        """Record an LLM invocation for cost tracking and compliance."""
        return await self.log_event(
            event_type="llm_call",
            agent=agent,
            action=f"Called {model}",
            session_id=session_id,
            details={
                "model": model,
                "prompt_summary": prompt_summary,
                "tokens_used": tokens_used,
            },
        )

    async def log_approval(
        self,
        agent: str,
        status: str,
        *,
        session_id: str = "",
        user_id: str = "",
        reason: str = "",
    ) -> dict[str, Any]:
        """Record a human approval decision."""
        return await self.log_event(
            event_type="approval",
            agent=agent,
            action=f"Approval {status}",
            session_id=session_id,
            user_id=user_id,
            details={"status": status, "reason": reason},
        )
