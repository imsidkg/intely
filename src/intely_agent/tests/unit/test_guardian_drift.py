"""Unit tests for Guardian Agent schema drift detection.

Includes synthetic EHR schema drift test cases covering common
real-world scenarios.
"""

from __future__ import annotations

import pytest

from src.intely_agent.agents.guardian import GuardianAgent
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever
from src.intely_agent.security.audit import AuditLogger


@pytest.fixture
def guardian() -> GuardianAgent:
    rag = HealthcareRAGRetriever()
    rag.seed_knowledge_base()
    return GuardianAgent(tenant_id="test-tenant", rag=rag, audit=AuditLogger("test-tenant"))


class TestSchemaDiffComputation:
    """Test the _compute_diff method with synthetic EHR schema changes."""

    def test_no_drift(self, guardian: GuardianAgent) -> None:
        """Identical schemas should produce no diff."""
        schema = {"Appointment": {"status": "string", "start": "instant"}}
        diff = guardian._compute_diff(schema, schema)
        assert diff == {}

    def test_field_added(self, guardian: GuardianAgent) -> None:
        """New optional field added to schema."""
        baseline = {"Patient": {"name": "HumanName", "birthDate": "date"}}
        current = {"Patient": {"name": "HumanName", "birthDate": "date", "deceased": "boolean"}}
        diff = guardian._compute_diff(baseline, current)
        assert diff  # should detect addition

    def test_field_removed(self, guardian: GuardianAgent) -> None:
        """Field removed from schema (breaking change)."""
        baseline = {
            "Appointment": {"status": "code", "start": "instant", "end": "instant"},
        }
        current = {
            "Appointment": {"status": "code", "start": "instant"},
            # "end" removed
        }
        diff = guardian._compute_diff(baseline, current)
        assert diff

    def test_field_type_changed(self, guardian: GuardianAgent) -> None:
        """Field type changed (e.g., Epic changes status representation)."""
        baseline = {"Appointment": {"status": "string"}}
        current = {"Appointment": {"status": "code"}}
        diff = guardian._compute_diff(baseline, current)
        assert diff

    def test_nested_field_changed(self, guardian: GuardianAgent) -> None:
        """Nested field change (common in FHIR extensions)."""
        baseline = {
            "Patient": {
                "extension": [
                    {"url": "http://hl7.org/fhir/us/core/StructureDefinition/us-core-race"},
                ]
            }
        }
        current = {
            "Patient": {
                "extension": [
                    # URL changed — this is a real Epic drift scenario
                    {"url": "http://open.epic.com/FHIR/StructureDefinition/patient-race"},
                ]
            }
        }
        diff = guardian._compute_diff(baseline, current)
        assert diff

    def test_cardinality_changed(self, guardian: GuardianAgent) -> None:
        """Field cardinality changed from single to array."""
        baseline = {"Observation": {"valueQuantity": {"value": 42.0}}}
        current = {"Observation": {"valueQuantity": [{"value": 42.0}, {"value": 43.0}]}}
        diff = guardian._compute_diff(baseline, current)
        assert diff

    def test_empty_schemas(self, guardian: GuardianAgent) -> None:
        """Empty schemas should produce no diff."""
        assert guardian._compute_diff({}, {}) == {}

    def test_baseline_empty(self, guardian: GuardianAgent) -> None:
        """Empty baseline should be handled (no crash)."""
        assert guardian._compute_diff({}, {"Patient": {"name": "string"}}) == {}

    def test_epic_appointment_status_drift(self, guardian: GuardianAgent) -> None:
        """Real-world scenario: Epic changes Appointment.status codes.

        Epic has historically changed the set of supported status codes
        (e.g., adding 'checked-in' or 'waitlist').
        """
        baseline = {
            "Appointment": {
                "status": {
                    "type": "code",
                    "values": ["proposed", "pending", "booked", "arrived",
                               "fulfilled", "cancelled", "noshow"],
                }
            }
        }
        current = {
            "Appointment": {
                "status": {
                    "type": "code",
                    "values": ["proposed", "pending", "booked", "arrived",
                               "fulfilled", "cancelled", "noshow",
                               "checked-in", "waitlist"],  # new values
                }
            }
        }
        diff = guardian._compute_diff(baseline, current)
        assert diff  # new enum values should be detected
