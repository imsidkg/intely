"""Unit tests for the RAG pipeline."""

from __future__ import annotations

import pytest

from src.intely_agent.rag.pipeline import HealthcareRAGRetriever, RAGConfig


@pytest.fixture
def rag() -> HealthcareRAGRetriever:
    retriever = HealthcareRAGRetriever(RAGConfig(score_threshold=0.3))
    retriever.seed_knowledge_base()
    return retriever


class TestHealthcareRAGRetriever:
    @pytest.mark.asyncio
    async def test_retrieve_fhir_patient(self, rag: HealthcareRAGRetriever) -> None:
        """Should retrieve FHIR Patient resource spec for patient-related queries."""
        results = await rag.retrieve("Patient demographics FHIR")
        assert len(results) > 0
        assert any("Patient" in r.content for r in results)

    @pytest.mark.asyncio
    async def test_retrieve_with_source_filter(self, rag: HealthcareRAGRetriever) -> None:
        """Should filter by source when specified."""
        results = await rag.retrieve("Patient", source_filter="fhir_r4")
        for r in results:
            assert r.source == "fhir_r4"

    @pytest.mark.asyncio
    async def test_retrieve_hl7_segments(self, rag: HealthcareRAGRetriever) -> None:
        """Should retrieve HL7 v2 segment specs."""
        results = await rag.retrieve("PID patient identifier HL7")
        assert len(results) > 0
        assert any("PID" in r.content for r in results)

    @pytest.mark.asyncio
    async def test_retrieve_mapping_templates(self, rag: HealthcareRAGRetriever) -> None:
        """Should retrieve existing mapping templates."""
        results = await rag.retrieve("Epic Patient sync template")
        assert len(results) > 0
        assert any("Epic" in r.content for r in results)

    @pytest.mark.asyncio
    async def test_retrieve_respects_top_k(self, rag: HealthcareRAGRetriever) -> None:
        """Should limit results to top_k."""
        results = await rag.retrieve("Patient", top_k=2)
        assert len(results) <= 2

    @pytest.mark.asyncio
    async def test_retrieve_empty_query(self, rag: HealthcareRAGRetriever) -> None:
        """Should handle empty/low-relevance queries gracefully."""
        results = await rag.retrieve("xyznonexistent")
        # May return 0 results or low-relevance ones
        assert isinstance(results, list)

    def test_seed_populates_store(self) -> None:
        """Seeding should populate the internal store."""
        rag = HealthcareRAGRetriever()
        assert len(rag._store) == 0
        rag.seed_knowledge_base()
        assert len(rag._store) > 0

    @pytest.mark.asyncio
    async def test_retrieve_scores_normalized(self, rag: HealthcareRAGRetriever) -> None:
        """All scores should be between 0 and 1."""
        results = await rag.retrieve("FHIR Appointment status")
        for r in results:
            assert 0.0 <= r.score <= 1.0
