"""RAG pipeline for healthcare integration knowledge.

Embeds and retrieves:
- FHIR R4 resource definitions and search parameters
- HL7 v2 segment/field specs
- Existing Intely mapping templates
- EHR-specific quirks and known issues (e.g., Epic non-standard extensions)
- Internal knowledge base articles

Chunking strategy:
- FHIR resources: one chunk per resource type (Patient, Appointment, etc.)
- HL7 segments: one chunk per segment (MSH, PID, OBX, etc.)
- Mapping templates: one chunk per template
- Knowledge base: 1000-token chunks with 200-token overlap
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import structlog

logger = structlog.get_logger()


@dataclass
class RetrievedChunk:
    """A single retrieved chunk from the vector store."""
    content: str
    metadata: dict[str, Any]
    score: float
    source: str  # e.g. "fhir_r4", "hl7_v2", "mapping_template", "knowledge_base"


@dataclass
class RAGConfig:
    """Configuration for the RAG pipeline."""
    embedding_model: str = "text-embedding-3-large"
    embedding_dimensions: int = 3072
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 8
    score_threshold: float = 0.7


class HealthcareRAGRetriever:
    """Retrieves relevant healthcare integration knowledge.

    In production, this connects to pgvector. For MVP, we use an
    in-memory store seeded with core FHIR/HL7 knowledge.
    """

    def __init__(self, config: RAGConfig | None = None) -> None:
        self.config = config or RAGConfig()
        self._store: list[dict[str, Any]] = []
        self._log = logger.bind(component="rag")

    def seed_knowledge_base(self) -> None:
        """Seed the vector store with core healthcare integration knowledge.

        In production this would be a batch job that embeds documents
        and writes to pgvector. For MVP we load into memory.
        """
        fhir_resources = self._load_fhir_resource_specs()
        hl7_segments = self._load_hl7_segment_specs()
        mapping_templates = self._load_mapping_templates()

        self._store.extend(fhir_resources)
        self._store.extend(hl7_segments)
        self._store.extend(mapping_templates)

        self._log.info(
            "knowledge_base_seeded",
            fhir_count=len(fhir_resources),
            hl7_count=len(hl7_segments),
            template_count=len(mapping_templates),
        )

    async def retrieve(
        self,
        query: str,
        *,
        source_filter: str | None = None,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant chunks for a query.

        In production this calls pgvector similarity search.
        MVP uses keyword matching as a placeholder.
        """
        k = top_k or self.config.top_k
        results: list[RetrievedChunk] = []

        query_lower = query.lower()
        for doc in self._store:
            if source_filter and doc.get("source") != source_filter:
                continue

            # Simple keyword relevance scoring (replaced by cosine similarity in prod)
            content_lower = doc["content"].lower()
            score = sum(1 for word in query_lower.split() if word in content_lower)
            normalized_score = min(score / max(len(query_lower.split()), 1), 1.0)

            if normalized_score >= self.config.score_threshold:
                results.append(
                    RetrievedChunk(
                        content=doc["content"],
                        metadata=doc.get("metadata", {}),
                        score=normalized_score,
                        source=doc.get("source", "unknown"),
                    )
                )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:k]

    # ── Knowledge Loaders ────────────────────────────────────────────────

    def _load_fhir_resource_specs(self) -> list[dict[str, Any]]:
        """Core FHIR R4 resource definitions for common healthcare integrations."""
        return [
            {
                "content": (
                    "FHIR R4 Patient Resource:\n"
                    "- identifier: array of Identifier (MRN, SSN, etc.)\n"
                    "- name: array of HumanName (family, given, prefix, suffix)\n"
                    "- telecom: array of ContactPoint (phone, email, fax)\n"
                    "- gender: code (male | female | other | unknown)\n"
                    "- birthDate: date (YYYY-MM-DD)\n"
                    "- address: array of Address (line, city, state, postalCode, country)\n"
                    "- maritalStatus: CodeableConcept\n"
                    "- communication: array (language, preferred)\n"
                    "PHI fields: identifier, name, telecom, birthDate, address\n"
                    "Required fields: none (all optional per spec, but identifier and name "
                    "are effectively required for real-world use)"
                ),
                "metadata": {"resource_type": "Patient", "standard": "fhir_r4"},
                "source": "fhir_r4",
            },
            {
                "content": (
                    "FHIR R4 Appointment Resource:\n"
                    "- identifier: array of Identifier\n"
                    "- status: code (proposed | pending | booked | arrived | fulfilled | "
                    "cancelled | noshow | entered-in-error | checked-in | waitlist)\n"
                    "- serviceCategory: array of CodeableConcept\n"
                    "- serviceType: array of CodeableConcept\n"
                    "- specialty: array of CodeableConcept\n"
                    "- appointmentType: CodeableConcept\n"
                    "- start: instant (required when status is booked)\n"
                    "- end: instant\n"
                    "- minutesDuration: positiveInt\n"
                    "- participant: array (actor, required, status) - REQUIRED\n"
                    "- reasonReference: array of Reference\n"
                    "PHI fields: participant (contains patient reference), reasonReference\n"
                    "Required fields: status, participant\n"
                    "Epic-specific: uses extension for department, may include custom "
                    "appointment type codes"
                ),
                "metadata": {"resource_type": "Appointment", "standard": "fhir_r4"},
                "source": "fhir_r4",
            },
            {
                "content": (
                    "FHIR R4 Observation Resource (Lab Results):\n"
                    "- identifier: array of Identifier\n"
                    "- status: code (registered | preliminary | final | amended | corrected "
                    "| cancelled | entered-in-error | unknown) - REQUIRED\n"
                    "- category: array of CodeableConcept (laboratory, vital-signs, etc.)\n"
                    "- code: CodeableConcept (LOINC code) - REQUIRED\n"
                    "- subject: Reference(Patient) - effectively required\n"
                    "- effectiveDateTime: dateTime\n"
                    "- valueQuantity: Quantity (value, unit, system, code)\n"
                    "- valueString: string (for text results)\n"
                    "- referenceRange: array (low, high, text)\n"
                    "- interpretation: array of CodeableConcept\n"
                    "PHI fields: subject, performer\n"
                    "Required fields: status, code\n"
                    "Common LOINC codes: 718-7 (Hemoglobin), 4548-4 (HbA1c), "
                    "2345-7 (Glucose)"
                ),
                "metadata": {"resource_type": "Observation", "standard": "fhir_r4"},
                "source": "fhir_r4",
            },
        ]

    def _load_hl7_segment_specs(self) -> list[dict[str, Any]]:
        """Core HL7 v2 segment definitions."""
        return [
            {
                "content": (
                    "HL7 v2 PID Segment (Patient Identification):\n"
                    "- PID-1: Set ID\n"
                    "- PID-3: Patient Identifier List (MRN) - PHI\n"
                    "- PID-5: Patient Name (family^given^middle) - PHI\n"
                    "- PID-7: Date/Time of Birth (YYYYMMDD) - PHI\n"
                    "- PID-8: Administrative Sex (M, F, O, U)\n"
                    "- PID-11: Patient Address - PHI\n"
                    "- PID-13: Phone Number - Home - PHI\n"
                    "- PID-14: Phone Number - Business - PHI\n"
                    "- PID-19: SSN Number - PHI\n"
                    "Mapping to FHIR Patient:\n"
                    "  PID-3 → Patient.identifier\n"
                    "  PID-5 → Patient.name\n"
                    "  PID-7 → Patient.birthDate\n"
                    "  PID-8 → Patient.gender (M→male, F→female, O→other, U→unknown)\n"
                    "  PID-11 → Patient.address\n"
                    "  PID-13 → Patient.telecom (use=home)\n"
                    "  PID-14 → Patient.telecom (use=work)"
                ),
                "metadata": {"segment": "PID", "standard": "hl7_v2"},
                "source": "hl7_v2",
            },
            {
                "content": (
                    "HL7 v2 OBX Segment (Observation/Result):\n"
                    "- OBX-1: Set ID\n"
                    "- OBX-2: Value Type (NM=numeric, ST=string, CE=coded)\n"
                    "- OBX-3: Observation Identifier (LOINC code)\n"
                    "- OBX-5: Observation Value\n"
                    "- OBX-6: Units (UCUM)\n"
                    "- OBX-7: References Range\n"
                    "- OBX-8: Interpretation Codes (H=high, L=low, N=normal)\n"
                    "- OBX-11: Observation Result Status (F=final, P=preliminary)\n"
                    "Mapping to FHIR Observation:\n"
                    "  OBX-3 → Observation.code\n"
                    "  OBX-5 + OBX-6 → Observation.valueQuantity\n"
                    "  OBX-7 → Observation.referenceRange\n"
                    "  OBX-8 → Observation.interpretation\n"
                    "  OBX-11 → Observation.status (F→final, P→preliminary)"
                ),
                "metadata": {"segment": "OBX", "standard": "hl7_v2"},
                "source": "hl7_v2",
            },
        ]

    def _load_mapping_templates(self) -> list[dict[str, Any]]:
        """Pre-built mapping templates from existing Intely integrations."""
        return [
            {
                "content": (
                    "Template: Epic → FHIR Patient Sync (Bidirectional)\n"
                    "Source: Epic FHIR R4 API\n"
                    "Target: Internal FHIR R4 Store\n"
                    "Mappings:\n"
                    "  Epic Patient.identifier[MRN] → Patient.identifier (type=MR)\n"
                    "  Epic Patient.name[official] → Patient.name (use=official)\n"
                    "  Epic Patient.telecom → Patient.telecom (filter active only)\n"
                    "  Epic Patient.extension[race] → Patient.extension[us-core-race]\n"
                    "  Epic Patient.extension[ethnicity] → Patient.extension[us-core-ethnicity]\n"
                    "Known quirks:\n"
                    "  - Epic sometimes returns multiple MRNs; prefer type='EMRN'\n"
                    "  - Epic date format may include timezone; normalize to UTC\n"
                    "  - Epic uses custom extension URLs; map to US Core profiles"
                ),
                "metadata": {
                    "template_name": "epic_patient_sync",
                    "source_system": "epic",
                    "resource_type": "Patient",
                },
                "source": "mapping_template",
            },
            {
                "content": (
                    "Template: Lab Results HL7 v2 → FHIR Observation\n"
                    "Source: HL7 v2.5.1 ORU^R01 message\n"
                    "Target: FHIR R4 Observation\n"
                    "Mappings:\n"
                    "  MSH-9 → determines message type (ORU^R01 = lab result)\n"
                    "  PID-3 → Observation.subject (resolve Patient reference)\n"
                    "  OBR-4 → Observation.code (order code → LOINC)\n"
                    "  OBX-3 → Observation.code (result LOINC)\n"
                    "  OBX-5 → Observation.valueQuantity.value\n"
                    "  OBX-6 → Observation.valueQuantity.unit\n"
                    "  OBX-7 → Observation.referenceRange\n"
                    "  OBX-14 → Observation.effectiveDateTime\n"
                    "Known quirks:\n"
                    "  - Some labs send OBX-2='TX' for text results; use valueString\n"
                    "  - Units may not be UCUM; map common variants\n"
                    "  - Multiple OBX segments = multiple Observations (one per result)"
                ),
                "metadata": {
                    "template_name": "hl7_lab_to_fhir",
                    "source_system": "hl7_v2",
                    "resource_type": "Observation",
                },
                "source": "mapping_template",
            },
        ]
