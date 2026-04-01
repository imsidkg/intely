"""Workflow Agent — generates deployable workflow definitions for Intely's visual builder."""

from __future__ import annotations

from typing import Any

from src.intely_agent.agents.base import BaseAgent
from src.intely_agent.models.schemas import AgentType, WorkflowDefinition
from src.intely_agent.prompts.workflow import WORKFLOW_SYSTEM_PROMPT, WORKFLOW_USER_PROMPT
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever


class WorkflowAgent(BaseAgent):
    """Converts mappings into complete visual workflow definitions.

    Input: IntegrationBrief + MappingResult
    Output: WorkflowDefinition (JSON for Intely visual builder)
    """

    agent_name = "workflow"

    def __init__(self, tenant_id: str, rag: HealthcareRAGRetriever, **kwargs: Any) -> None:
        super().__init__(tenant_id, **kwargs)
        self.rag = rag

    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        brief = state["integration_brief"]
        mapping = state["mapping_result"]
        session_id = state.get("session_id", "")

        self._log.info("workflow_generation_started", brief_id=brief.id)

        rag_chunks = await self.rag.retrieve(
            f"workflow {brief.source_system} {brief.target_system}",
            top_k=3,
        )
        rag_context = "\n\n".join(c.content for c in rag_chunks) if rag_chunks else "None"

        user_prompt = WORKFLOW_USER_PROMPT.format(
            integration_brief=brief.model_dump_json(indent=2),
            mapping_result=mapping.model_dump_json(indent=2),
            rag_context=rag_context,
        )

        workflow = await self.call_llm(
            system_prompt=WORKFLOW_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            output_schema=WorkflowDefinition,
            session_id=session_id,
        )

        workflow.tenant_id = self.tenant_id
        workflow.brief_id = brief.id
        workflow.mapping_id = mapping.id

        await self.audit.log_event(
            event_type="workflow_generated",
            agent=self.agent_name,
            action="Generated workflow definition",
            session_id=session_id,
            details={
                "workflow_id": workflow.id,
                "step_count": len(workflow.steps),
                "has_error_handling": workflow.error_handling != "{}",
            },
        )

        self._log.info("workflow_complete", workflow_id=workflow.id, steps=len(workflow.steps))

        return {
            "workflow_definition": workflow,
            "current_agent": AgentType.WORKFLOW,
            "completed_steps": state.get("completed_steps", []) + ["workflow"],
        }
