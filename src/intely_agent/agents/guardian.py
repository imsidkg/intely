"""Guardian (Self-Healing) Agent — monitors for schema drift and proposes fixes."""

from __future__ import annotations

from typing import Any

from deepdiff import DeepDiff

from src.intely_agent.agents.base import BaseAgent
from src.intely_agent.models.schemas import (
    AgentType,
    ApprovalStatus,
    DriftReport,
    DriftSeverity,
)
from src.intely_agent.prompts.guardian import GUARDIAN_ANALYSIS_PROMPT, GUARDIAN_SYSTEM_PROMPT
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever


class GuardianAgent(BaseAgent):
    """Detects schema drift and proposes self-healing mapping updates.

    Runs on a schedule (default: hourly) for each deployed workflow.
    Compares current endpoint schemas against stored baselines.
    """

    agent_name = "guardian"

    def __init__(self, tenant_id: str, rag: HealthcareRAGRetriever, **kwargs: Any) -> None:
        super().__init__(tenant_id, **kwargs)
        self.rag = rag

    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        """Check for schema drift and propose fixes if found."""
        workflow = state["workflow_definition"]
        mapping = state["mapping_result"]
        session_id = state.get("session_id", "")

        self._log.info("guardian_check_started", workflow_id=workflow.id)

        # Compare current schema against baseline
        baseline_schema = state.get("baseline_schema", {})
        current_schema = await self._fetch_current_schema(workflow)
        schema_diff = self._compute_diff(baseline_schema, current_schema)

        if not schema_diff:
            self._log.info("no_drift_detected", workflow_id=workflow.id)
            return {
                "drift_report": None,
                "current_agent": AgentType.GUARDIAN,
                "completed_steps": state.get("completed_steps", []) + ["guardian_check"],
            }

        # Drift detected — use LLM to analyze and propose fixes
        rag_chunks = await self.rag.retrieve(
            f"schema drift {workflow.name}",
            top_k=3,
        )
        rag_context = "\n\n".join(c.content for c in rag_chunks) if rag_chunks else "None"

        user_prompt = GUARDIAN_ANALYSIS_PROMPT.format(
            workflow_definition=workflow.model_dump_json(indent=2),
            current_mappings=mapping.model_dump_json(indent=2),
            schema_diff=str(schema_diff),
            rag_context=rag_context,
        )

        drift_report = await self.call_llm(
            system_prompt=GUARDIAN_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            output_schema=DriftReport,
            session_id=session_id,
        )

        drift_report.tenant_id = self.tenant_id
        drift_report.workflow_id = workflow.id

        # Determine if auto-fix is safe
        needs_approval = drift_report.overall_severity in (
            DriftSeverity.HIGH,
            DriftSeverity.CRITICAL,
        )

        await self.audit.log_event(
            event_type="drift_detected",
            agent=self.agent_name,
            action="Schema drift analysis complete",
            session_id=session_id,
            details={
                "report_id": drift_report.id,
                "drift_count": len(drift_report.drifts),
                "severity": drift_report.overall_severity.value,
                "auto_fixable": drift_report.auto_fixable,
                "needs_approval": needs_approval,
            },
        )

        self._log.warning(
            "drift_detected",
            workflow_id=workflow.id,
            severity=drift_report.overall_severity.value,
            drift_count=len(drift_report.drifts),
        )

        return {
            "drift_report": drift_report,
            "current_agent": AgentType.GUARDIAN,
            "approval_status": (
                ApprovalStatus.PENDING if needs_approval else ApprovalStatus.AUTO_APPROVED
            ),
            "completed_steps": state.get("completed_steps", []) + ["guardian_analysis"],
        }

    def _compute_diff(
        self,
        baseline: dict[str, Any],
        current: dict[str, Any],
    ) -> dict[str, Any]:
        """Compute structural diff between baseline and current schema."""
        if not baseline or not current:
            return {}

        diff = DeepDiff(
            baseline,
            current,
            ignore_order=True,
            verbose_level=2,
        )
        return dict(diff) if diff else {}

    async def _fetch_current_schema(self, workflow: Any) -> dict[str, Any]:
        """Fetch the current schema from the endpoint.

        In production, this would:
        1. Call FHIR CapabilityStatement
        2. Fetch OpenAPI spec
        3. Probe HL7 v2 metadata
        """
        # MVP placeholder
        return {}
