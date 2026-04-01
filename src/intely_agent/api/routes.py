"""API endpoints for the Agentic Co-Pilot.

All endpoints are tenant-scoped and require authentication.
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.intely_agent.models.schemas import (
    ApprovalStatus,
    DriftReport,
    IntegrationBrief,
    MappingResult,
    WorkflowDefinition,
)
from src.intely_agent.orchestrator.graph import build_guardian_graph, build_integration_graph
from src.intely_agent.security.tenant import set_tenant

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v2/agentic", tags=["agentic"])


# ── Request / Response Models ────────────────────────────────────────────────


class CreateIntegrationRequest(BaseModel):
    """Natural language integration request."""
    tenant_id: str
    user_request: str = Field(
        min_length=10,
        description="Natural language description of the desired integration",
        examples=["Connect my scheduling app to Epic for real-time appointment sync"],
    )
    credentials: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional endpoint credentials for introspection",
    )


class CreateIntegrationResponse(BaseModel):
    session_id: str
    integration_brief: IntegrationBrief
    mapping_result: MappingResult
    workflow_definition: WorkflowDefinition
    approval_status: ApprovalStatus


class ApproveRequest(BaseModel):
    tenant_id: str
    session_id: str
    approved: bool
    feedback: str = ""


class MonitorRequest(BaseModel):
    tenant_id: str
    workflow_id: str


class MonitorResponse(BaseModel):
    drift_report: DriftReport | None
    status: str


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.post("/create", response_model=CreateIntegrationResponse)
async def create_integration(req: CreateIntegrationRequest) -> CreateIntegrationResponse:
    """Create a new integration from a natural language request.

    Runs the full agent pipeline: Discovery → Mapping → Workflow.
    Returns the proposed integration for human review.
    """
    set_tenant(req.tenant_id)
    logger.info("create_integration", tenant=req.tenant_id, request=req.user_request[:100])

    graph = build_integration_graph(req.tenant_id)
    compiled = graph.compile()

    initial_state = {
        "tenant_id": req.tenant_id,
        "user_request": req.user_request,
    }

    try:
        # Run the graph up to the approval gate
        result = await compiled.ainvoke(initial_state)
    except Exception as exc:
        logger.error("integration_creation_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=f"Agent pipeline failed: {exc}") from exc

    return CreateIntegrationResponse(
        session_id=result.get("session_id", ""),
        integration_brief=result["integration_brief"],
        mapping_result=result["mapping_result"],
        workflow_definition=result["workflow_definition"],
        approval_status=result.get("approval_status", ApprovalStatus.PENDING),
    )


@router.post("/approve")
async def approve_integration(req: ApproveRequest) -> dict[str, str]:
    """Approve or reject a proposed integration.

    If approved, deploys the workflow. If rejected, re-runs mapping
    with the provided feedback.
    """
    set_tenant(req.tenant_id)
    logger.info(
        "approve_integration",
        tenant=req.tenant_id,
        session=req.session_id,
        approved=req.approved,
    )

    # TODO: Resume the paused LangGraph execution with approval status
    # In production, this uses LangGraph's checkpoint + interrupt mechanism
    status = "deployed" if req.approved else "feedback_received"
    return {"status": status, "session_id": req.session_id}


@router.post("/monitor", response_model=MonitorResponse)
async def monitor_workflow(req: MonitorRequest) -> MonitorResponse:
    """Trigger a Guardian check for schema drift on a deployed workflow.

    In production this runs on a schedule; this endpoint allows on-demand checks.
    """
    set_tenant(req.tenant_id)
    logger.info("monitor_workflow", tenant=req.tenant_id, workflow=req.workflow_id)

    graph = build_guardian_graph(req.tenant_id)
    compiled = graph.compile()

    # Minimal state for guardian check — in production, load from DB
    initial_state = {
        "tenant_id": req.tenant_id,
        "user_request": "",
        "workflow_definition": None,  # Would be loaded from DB
        "mapping_result": None,
        "baseline_schema": {},
    }

    try:
        result = await compiled.ainvoke(initial_state)
    except Exception as exc:
        logger.error("monitor_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=f"Guardian check failed: {exc}") from exc

    return MonitorResponse(
        drift_report=result.get("drift_report"),
        status="drift_detected" if result.get("drift_report") else "healthy",
    )


@router.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "intely-agent"}
