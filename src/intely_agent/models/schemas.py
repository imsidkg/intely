"""Core domain models for the Agentic Co-Pilot.

All models use Pydantic v2 for validation and structured LLM output.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────────────

class AgentType(str, Enum):
    DISCOVERY = "discovery"
    SEMANTIC_MAPPING = "semantic_mapping"
    WORKFLOW = "workflow"
    GUARDIAN = "guardian"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    AUTO_APPROVED = "auto_approved"


class DriftSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IntegrationStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    DEPLOYED = "deployed"
    PAUSED = "paused"
    ERROR = "error"


class DataStandard(str, Enum):
    FHIR_R4 = "fhir_r4"
    HL7_V2 = "hl7_v2"
    CCD = "ccd"
    CUSTOM_JSON = "custom_json"
    CSV = "csv"


# ── Discovery Agent Models ───────────────────────────────────────────────────

class EndpointInfo(BaseModel):
    """Discovered API endpoint metadata."""
    url: str
    method: str = "GET"
    resource_type: str
    data_standard: DataStandard
    auth_type: str = "oauth2"
    supported_operations: list[str] = Field(default_factory=list)
    sample_schema: str = Field(default="", description="JSON string of sample schema")


class IntegrationBrief(BaseModel):
    """Output of the Discovery Agent: a structured summary of what needs to be integrated."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str
    title: str
    description: str
    source_system: str
    target_system: str
    source_endpoints: list[EndpointInfo]
    target_endpoints: list[EndpointInfo]
    data_standards: list[DataStandard]
    estimated_complexity: str = Field(description="low | medium | high")
    confidence_score: float = Field(ge=0.0, le=1.0)
    phi_fields_detected: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ── Semantic Mapping Agent Models ────────────────────────────────────────────

class FieldMapping(BaseModel):
    """A single source → target field mapping."""
    source_path: str = Field(description="JSONPath or FHIR path in source schema")
    target_path: str = Field(description="JSONPath or FHIR path in target schema")
    transform: str | None = Field(
        default=None,
        description="Transformation expression, e.g. 'date_format(source, \"%Y-%m-%d\")'",
    )
    confidence: float = Field(ge=0.0, le=1.0)
    is_phi: bool = False
    is_required: bool = False
    notes: str = ""


class MappingResult(BaseModel):
    """Output of the Semantic Mapping Agent."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    brief_id: str
    tenant_id: str
    mappings: list[FieldMapping]
    unmapped_source_fields: list[str] = Field(default_factory=list)
    unmapped_target_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    overall_confidence: float = Field(ge=0.0, le=1.0)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ── Workflow Agent Models ────────────────────────────────────────────────────

class WorkflowStepPosition(BaseModel):
    """Canvas position for visual builder."""
    x: float = 0
    y: float = 0


class WorkflowStep(BaseModel):
    """A single step in the visual workflow."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: str = Field(description="trigger | connector | transform | condition | action")
    name: str
    config: str = Field(default="{}", description="JSON string of step configuration")
    position: WorkflowStepPosition = Field(default_factory=WorkflowStepPosition)
    next_steps: list[str] = Field(default_factory=list)


class WorkflowDefinition(BaseModel):
    """Complete workflow compatible with Intely visual builder JSON format."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str
    brief_id: str
    mapping_id: str
    name: str
    description: str
    version: int = 1
    steps: list[WorkflowStep]
    error_handling: str = Field(default="{}", description="JSON string of error handling config")
    retry_policy: str = Field(
        default='{"max_retries": 3, "backoff": "exponential"}',
        description="JSON string of retry policy",
    )
    notifications: str = Field(default="{}", description="JSON string of notification config")
    status: IntegrationStatus = IntegrationStatus.DRAFT
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ── Guardian Agent Models ────────────────────────────────────────────────────

class SchemaDrift(BaseModel):
    """A detected difference between expected and actual schema."""
    field_path: str
    change_type: str = Field(description="added | removed | type_changed | renamed")
    old_value: Any = None
    new_value: Any = None
    severity: DriftSeverity
    suggested_fix: str = ""


class DriftReport(BaseModel):
    """Output of the Guardian Agent's schema comparison."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    workflow_id: str
    tenant_id: str
    endpoint_url: str
    drifts: list[SchemaDrift]
    overall_severity: DriftSeverity
    auto_fixable: bool
    proposed_mapping_changes: list[FieldMapping] = Field(default_factory=list)
    detected_at: datetime = Field(default_factory=datetime.utcnow)


# ── Orchestrator State ───────────────────────────────────────────────────────

class OrchestratorState(BaseModel):
    """Shared state passed between agents (Pydantic version for validation/serialization)."""
    # Request context
    tenant_id: str
    user_request: str
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Agent outputs (populated progressively)
    integration_brief: IntegrationBrief | None = None
    mapping_result: MappingResult | None = None
    workflow_definition: WorkflowDefinition | None = None
    drift_report: DriftReport | None = None

    # Control flow
    current_agent: AgentType | None = None
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    human_feedback: str = ""
    errors: list[str] = Field(default_factory=list)
    completed_steps: list[str] = Field(default_factory=list)

    # Audit
    audit_trail: list[dict[str, Any]] = Field(default_factory=list)


# LangGraph requires TypedDict for state (not Pydantic BaseModel)
from typing import TypedDict  # noqa: E402


class GraphState(TypedDict, total=False):
    """LangGraph-compatible state dict. Mirrors OrchestratorState fields."""
    tenant_id: str
    user_request: str
    session_id: str
    integration_brief: IntegrationBrief | None
    mapping_result: MappingResult | None
    workflow_definition: WorkflowDefinition | None
    drift_report: DriftReport | None
    current_agent: AgentType | None
    approval_status: ApprovalStatus
    human_feedback: str
    errors: list[str]
    completed_steps: list[str]
    audit_trail: list[dict[str, Any]]
    baseline_schema: dict[str, Any]
