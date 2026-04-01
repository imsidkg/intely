"""Semantic Mapping Agent — generates field-level mappings with transformations.

This is the core intelligence of the integration co-pilot. It uses RAG over
existing mapping templates, FHIR/HL7 specs, and EHR-specific knowledge to
produce high-confidence field mappings.
"""

from __future__ import annotations

from typing import Any

from src.intely_agent.agents.base import BaseAgent
from src.intely_agent.models.schemas import AgentType, MappingResult
from src.intely_agent.prompts.mapping import (
    MAPPING_FEW_SHOT,
    MAPPING_SYSTEM_PROMPT,
    MAPPING_USER_PROMPT,
)
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever


class SemanticMappingAgent(BaseAgent):
    """Maps fields between source and target schemas using LLM + RAG.

    Input: IntegrationBrief from Discovery Agent
    Output: MappingResult with field-level mappings, transforms, and PHI flags
    """

    agent_name = "semantic_mapping"

    def __init__(self, tenant_id: str, rag: HealthcareRAGRetriever, **kwargs: Any) -> None:
        super().__init__(tenant_id, **kwargs)
        self.rag = rag

    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        """Execute mapping: analyze schemas → retrieve templates → generate mappings."""
        brief = state["integration_brief"]
        session_id = state.get("session_id", "")

        self._log.info("mapping_started", brief_id=brief.id)

        # Build search query from the integration brief
        search_query = self._build_search_query(brief)

        # Retrieve relevant mapping templates and specs
        rag_chunks = await self.rag.retrieve(search_query, top_k=8)
        rag_context = "\n\n---\n\n".join(
            f"[{chunk.source}] (relevance: {chunk.score:.2f})\n{chunk.content}"
            for chunk in rag_chunks
        ) if rag_chunks else "No relevant templates found."

        # Extract schemas from the brief
        source_schema = self._extract_schema_description(brief.source_endpoints)
        target_schema = self._extract_schema_description(brief.target_endpoints)

        # Build prompts
        user_prompt = MAPPING_USER_PROMPT.format(
            integration_brief=brief.model_dump_json(indent=2),
            source_schema=source_schema,
            target_schema=target_schema,
            rag_context=rag_context,
        )

        system_prompt = MAPPING_SYSTEM_PROMPT + "\n\n" + MAPPING_FEW_SHOT

        # Call LLM with structured output
        mapping = await self.call_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=MappingResult,
            session_id=session_id,
        )

        # Ensure correct IDs
        mapping.tenant_id = self.tenant_id
        mapping.brief_id = brief.id

        # Log PHI field access
        phi_fields = [m for m in mapping.mappings if m.is_phi]
        if phi_fields:
            await self.audit.log_event(
                event_type="phi_mapping",
                agent=self.agent_name,
                action="Mapped PHI fields",
                session_id=session_id,
                phi_accessed=True,
                details={
                    "phi_field_count": len(phi_fields),
                    "phi_paths": [m.source_path for m in phi_fields],
                },
            )

        await self.audit.log_event(
            event_type="mapping_complete",
            agent=self.agent_name,
            action="Generated field mappings",
            session_id=session_id,
            details={
                "mapping_id": mapping.id,
                "total_mappings": len(mapping.mappings),
                "overall_confidence": mapping.overall_confidence,
                "unmapped_source": len(mapping.unmapped_source_fields),
                "unmapped_target": len(mapping.unmapped_target_fields),
                "warnings": mapping.warnings,
            },
        )

        self._log.info(
            "mapping_complete",
            mapping_id=mapping.id,
            total_mappings=len(mapping.mappings),
            confidence=mapping.overall_confidence,
        )

        return {
            "mapping_result": mapping,
            "current_agent": AgentType.SEMANTIC_MAPPING,
            "completed_steps": state.get("completed_steps", []) + ["semantic_mapping"],
        }

    def _build_search_query(self, brief: Any) -> str:
        """Build an optimized RAG query from the integration brief."""
        parts = [
            brief.source_system,
            brief.target_system,
        ]
        for ep in brief.source_endpoints + brief.target_endpoints:
            parts.append(ep.resource_type)
            parts.append(ep.data_standard.value)
        return " ".join(parts)

    def _extract_schema_description(self, endpoints: list[Any]) -> str:
        """Build a human-readable schema description from endpoints."""
        if not endpoints:
            return "No schema available"

        parts = []
        for ep in endpoints:
            desc = (
                f"Endpoint: {ep.url}\n"
                f"Resource: {ep.resource_type}\n"
                f"Standard: {ep.data_standard.value}\n"
                f"Operations: {', '.join(ep.supported_operations)}"
            )
            if ep.sample_schema:
                desc += f"\nSample Schema: {ep.sample_schema}"
            parts.append(desc)
        return "\n\n".join(parts)
