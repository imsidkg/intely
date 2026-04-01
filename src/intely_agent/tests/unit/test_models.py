"""Unit tests for Pydantic models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.intely_agent.models.schemas import (
    ApprovalStatus,
    DataStandard,
    DriftSeverity,
    EndpointInfo,
    FieldMapping,
    IntegrationBrief,
    MappingResult,
    OrchestratorState,
    SchemaDrift,
    WorkflowStep,
)


class TestFieldMapping:
    def test_valid_mapping(self) -> None:
        m = FieldMapping(
            source_path="PID-3",
            target_path="Patient.identifier",
            confidence=0.95,
            is_phi=True,
            is_required=True,
        )
        assert m.confidence == 0.95
        assert m.is_phi is True

    def test_confidence_bounds(self) -> None:
        with pytest.raises(ValidationError):
            FieldMapping(
                source_path="a",
                target_path="b",
                confidence=1.5,  # > 1.0
            )

    def test_optional_transform(self) -> None:
        m = FieldMapping(source_path="a", target_path="b", confidence=0.8)
        assert m.transform is None


class TestIntegrationBrief:
    def test_minimal_brief(self) -> None:
        brief = IntegrationBrief(
            tenant_id="t1",
            title="Test",
            description="Desc",
            source_system="epic",
            target_system="fhir",
            source_endpoints=[],
            target_endpoints=[],
            data_standards=[DataStandard.FHIR_R4],
            estimated_complexity="low",
            confidence_score=0.8,
        )
        assert brief.tenant_id == "t1"
        assert brief.id  # auto-generated

    def test_confidence_bounds(self) -> None:
        with pytest.raises(ValidationError):
            IntegrationBrief(
                tenant_id="t1",
                title="T",
                description="D",
                source_system="a",
                target_system="b",
                source_endpoints=[],
                target_endpoints=[],
                data_standards=[],
                estimated_complexity="low",
                confidence_score=-0.1,
            )


class TestSchemaDrift:
    def test_drift_creation(self) -> None:
        drift = SchemaDrift(
            field_path="Appointment.status",
            change_type="type_changed",
            old_value="string",
            new_value="code",
            severity=DriftSeverity.HIGH,
            suggested_fix="Update mapping to handle code type",
        )
        assert drift.severity == DriftSeverity.HIGH


class TestOrchestratorState:
    def test_initial_state(self) -> None:
        state = OrchestratorState(
            tenant_id="t1",
            user_request="Connect Epic to scheduling app",
        )
        assert state.approval_status == ApprovalStatus.PENDING
        assert state.integration_brief is None
        assert state.errors == []
        assert state.session_id  # auto-generated
