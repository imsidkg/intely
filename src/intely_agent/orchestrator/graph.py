"""LangGraph orchestrator — the main state machine coordinating all agents.

Graph structure:
    START → discovery → mapping → workflow → approval_gate → deploy → END
                                                    ↓ (rejected)
                                               human_feedback → mapping (retry)

Guardian runs as a separate scheduled graph:
    START → guardian_check → [drift?] → re_mapping → approval_gate → apply_fix → END
"""

from __future__ import annotations

from typing import Any, Literal

import structlog
from langgraph.graph import END, START, StateGraph

from src.intely_agent.agents.discovery import DiscoveryAgent
from src.intely_agent.agents.guardian import GuardianAgent
from src.intely_agent.agents.semantic_mapping import SemanticMappingAgent
from src.intely_agent.agents.workflow import WorkflowAgent
from src.intely_agent.models.schemas import ApprovalStatus, GraphState
from src.intely_agent.rag.pipeline import HealthcareRAGRetriever
from src.intely_agent.security.audit import AuditLogger

logger = structlog.get_logger()


def build_integration_graph(tenant_id: str) -> StateGraph:
    """Build the main integration creation graph.

    This is the primary flow: user request → discovery → mapping → workflow → deploy.
    """
    rag = HealthcareRAGRetriever()
    rag.seed_knowledge_base()
    audit = AuditLogger(tenant_id)

    discovery = DiscoveryAgent(tenant_id, rag=rag, audit=audit)
    mapping = SemanticMappingAgent(tenant_id, rag=rag, audit=audit)
    workflow = WorkflowAgent(tenant_id, rag=rag, audit=audit)

    # ── Node functions ───────────────────────────────────────────────────

    async def discovery_node(state: dict[str, Any]) -> dict[str, Any]:
        return await discovery.run(state)

    async def mapping_node(state: dict[str, Any]) -> dict[str, Any]:
        return await mapping.run(state)

    async def workflow_node(state: dict[str, Any]) -> dict[str, Any]:
        return await workflow.run(state)

    async def approval_gate(state: dict[str, Any]) -> dict[str, Any]:
        """Human-in-the-loop checkpoint.

        LangGraph's interrupt mechanism pauses here until a human
        approves, rejects, or provides feedback.
        """
        await audit.log_event(
            event_type="approval_requested",
            agent="orchestrator",
            action="Workflow pending human approval",
            session_id=state.get("session_id", ""),
            details={
                "workflow_id": (
                    state["workflow_definition"].id if state.get("workflow_definition") else None
                ),
            },
        )
        # The actual pause is handled by LangGraph's interrupt_before
        return {"approval_status": ApprovalStatus.PENDING}

    async def deploy_node(state: dict[str, Any]) -> dict[str, Any]:
        """Deploy the approved workflow to Intely's execution engine."""
        workflow_def = state["workflow_definition"]

        await audit.log_event(
            event_type="workflow_deployed",
            agent="orchestrator",
            action=f"Deployed workflow {workflow_def.id}",
            session_id=state.get("session_id", ""),
            details={"workflow_id": workflow_def.id},
        )

        logger.info("workflow_deployed", workflow_id=workflow_def.id)

        # TODO: Call Intely platform API to deploy the workflow
        # await intely_client.deploy_workflow(workflow_def.model_dump())

        return {
            "completed_steps": state.get("completed_steps", []) + ["deployed"],
        }

    async def handle_rejection(state: dict[str, Any]) -> dict[str, Any]:
        """Process human feedback after rejection and prepare for retry."""
        feedback = state.get("human_feedback", "")
        logger.info("handling_rejection", feedback=feedback[:100])

        return {
            "completed_steps": state.get("completed_steps", []) + ["feedback_incorporated"],
        }

    # ── Routing ──────────────────────────────────────────────────────────

    def route_after_approval(
        state: dict[str, Any],
    ) -> Literal["deploy", "handle_rejection"]:
        if state.get("approval_status") == ApprovalStatus.APPROVED:
            return "deploy"
        return "handle_rejection"

    # ── Build Graph ──────────────────────────────────────────────────────

    graph = StateGraph(GraphState)

    # Add nodes
    graph.add_node("discovery", discovery_node)
    graph.add_node("mapping", mapping_node)
    graph.add_node("workflow", workflow_node)
    graph.add_node("approval_gate", approval_gate)
    graph.add_node("deploy", deploy_node)
    graph.add_node("handle_rejection", handle_rejection)

    # Add edges (linear flow with approval branch)
    graph.add_edge(START, "discovery")
    graph.add_edge("discovery", "mapping")
    graph.add_edge("mapping", "workflow")
    graph.add_edge("workflow", "approval_gate")

    # Conditional: approved → deploy, rejected → feedback → re-map
    graph.add_conditional_edges(
        "approval_gate",
        route_after_approval,
        {"deploy": "deploy", "handle_rejection": "handle_rejection"},
    )

    graph.add_edge("deploy", END)
    graph.add_edge("handle_rejection", "mapping")  # retry after feedback

    return graph


def build_guardian_graph(tenant_id: str) -> StateGraph:
    """Build the Guardian (self-healing) monitoring graph.

    Runs on a schedule to check for schema drift on deployed workflows.
    """
    rag = HealthcareRAGRetriever()
    rag.seed_knowledge_base()
    audit = AuditLogger(tenant_id)

    guardian = GuardianAgent(tenant_id, rag=rag, audit=audit)
    mapping = SemanticMappingAgent(tenant_id, rag=rag, audit=audit)

    async def guardian_check(state: dict[str, Any]) -> dict[str, Any]:
        return await guardian.run(state)

    async def re_mapping(state: dict[str, Any]) -> dict[str, Any]:
        return await mapping.run(state)

    async def apply_fix(state: dict[str, Any]) -> dict[str, Any]:
        """Apply the auto-approved or human-approved fix."""
        await audit.log_event(
            event_type="drift_fix_applied",
            agent="guardian",
            action="Applied schema drift fix",
            session_id=state.get("session_id", ""),
            details={
                "drift_report_id": (
                    state["drift_report"].id if state.get("drift_report") else None
                ),
            },
        )
        return {"completed_steps": state.get("completed_steps", []) + ["fix_applied"]}

    def route_after_guardian(
        state: dict[str, Any],
    ) -> Literal["re_mapping", "__end__"]:
        if state.get("drift_report") and state["drift_report"].drifts:
            return "re_mapping"
        return "__end__"

    def route_after_approval(
        state: dict[str, Any],
    ) -> Literal["apply_fix", "__end__"]:
        status = state.get("approval_status")
        if status in (ApprovalStatus.APPROVED, ApprovalStatus.AUTO_APPROVED):
            return "apply_fix"
        return "__end__"

    graph = StateGraph(GraphState)

    graph.add_node("guardian_check", guardian_check)
    graph.add_node("re_mapping", re_mapping)
    graph.add_node("approval_gate_guardian", lambda s: {
        "approval_status": s.get("approval_status", ApprovalStatus.PENDING),
    })
    graph.add_node("apply_fix", apply_fix)

    graph.add_edge(START, "guardian_check")
    graph.add_conditional_edges(
        "guardian_check",
        route_after_guardian,
        {"re_mapping": "re_mapping", "__end__": END},
    )
    graph.add_edge("re_mapping", "approval_gate_guardian")
    graph.add_conditional_edges(
        "approval_gate_guardian",
        route_after_approval,
        {"apply_fix": "apply_fix", "__end__": END},
    )
    graph.add_edge("apply_fix", END)

    return graph
