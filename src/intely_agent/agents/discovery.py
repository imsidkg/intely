"""Discovery Agent — introspects APIs, discovers schemas, produces Integration Briefs."""

from __future__ import annotations

from typing import Any

from src.intely_agent.agents.base import BaseAgent
from src.intely_agent.models.schemas import AgentType, IntegrationBrief
from src.intely_agent.prompts.discovery import (
    DISCOVERY_FEW_SHOT,
    DISCOVERY_SYSTEM_PROMPT,
    DISCOVERY_USER_PROMPT,
)
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever


class DiscoveryAgent(BaseAgent):
    """Analyzes user requests and discovers integration endpoints.

    Input: Natural language request + optional endpoint credentials
    Output: Structured IntegrationBrief with confidence score
    """

    agent_name = "discovery"

    def __init__(self, tenant_id: str, rag: HealthcareRAGRetriever, **kwargs: Any) -> None:
        super().__init__(tenant_id, **kwargs)
        self.rag = rag

    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        """Execute discovery: parse request → introspect endpoints → produce brief."""
        user_request = state["user_request"]
        session_id = state.get("session_id", "")

        self._log.info("discovery_started", request=user_request[:100])

        # Retrieve relevant knowledge for this request
        rag_chunks = await self.rag.retrieve(
            user_request,
            source_filter=None,  # search all sources
            top_k=5,
        )
        rag_context = "\n\n".join(chunk.content for chunk in rag_chunks) if rag_chunks else "None"

        # Attempt endpoint introspection (placeholder for MVP)
        endpoint_metadata = await self._introspect_endpoints(state)

        # Build the user prompt with context
        user_prompt = DISCOVERY_USER_PROMPT.format(
            user_request=user_request,
            rag_context=rag_context,
            endpoint_metadata=endpoint_metadata,
        )

        system_prompt = DISCOVERY_SYSTEM_PROMPT + "\n\n" + DISCOVERY_FEW_SHOT

        # Call LLM with structured output
        brief = await self.call_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=IntegrationBrief,
            session_id=session_id,
        )

        # Ensure tenant_id is correct
        brief.tenant_id = self.tenant_id

        await self.audit.log_event(
            event_type="discovery_complete",
            agent=self.agent_name,
            action="Produced integration brief",
            session_id=session_id,
            details={
                "brief_id": brief.id,
                "confidence": brief.confidence_score,
                "complexity": brief.estimated_complexity,
                "phi_fields": brief.phi_fields_detected,
            },
        )

        self._log.info(
            "discovery_complete",
            brief_id=brief.id,
            confidence=brief.confidence_score,
        )

        return {
            "integration_brief": brief,
            "current_agent": AgentType.DISCOVERY,
            "completed_steps": state.get("completed_steps", []) + ["discovery"],
        }

    async def _introspect_endpoints(self, state: dict[str, Any]) -> str:
        """Attempt to introspect API endpoints if credentials are provided.

        In production, this would:
        1. Call the FHIR capability statement endpoint
        2. Parse OpenAPI/Swagger specs
        3. Probe HL7 v2 metadata
        """
        # MVP: Return placeholder — real introspection comes in Phase 2
        return "No endpoint credentials provided. Using knowledge base for schema inference."
