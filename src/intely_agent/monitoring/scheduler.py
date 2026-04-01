"""Guardian Agent scheduler — runs periodic drift checks on deployed workflows.

In production, this would be triggered by:
1. Kubernetes CronJob
2. Celery Beat
3. APScheduler

For MVP, this provides the core scheduling logic.
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

from config.settings import settings
from src.intely_agent.orchestrator.graph import build_guardian_graph

logger = structlog.get_logger()


async def run_guardian_check(
    tenant_id: str,
    workflow_id: str,
    *,
    workflow_state: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Run a single Guardian check for a deployed workflow.

    Returns the drift report if drift was detected, None otherwise.
    """
    graph = build_guardian_graph(tenant_id)
    compiled = graph.compile()

    state = {
        "tenant_id": tenant_id,
        "user_request": "",
        "session_id": f"guardian-{workflow_id}",
        **(workflow_state or {}),
    }

    try:
        result = await compiled.ainvoke(state)
        drift_report = result.get("drift_report")

        if drift_report:
            logger.warning(
                "drift_detected_by_scheduler",
                tenant_id=tenant_id,
                workflow_id=workflow_id,
                severity=drift_report.overall_severity.value,
            )
        return drift_report

    except Exception as exc:
        logger.error(
            "guardian_check_failed",
            tenant_id=tenant_id,
            workflow_id=workflow_id,
            error=str(exc),
        )
        return None


async def guardian_loop(
    tenant_id: str,
    workflow_ids: list[str],
) -> None:
    """Continuously monitor a set of workflows for schema drift.

    Runs every `guardian_poll_interval_seconds` (default: 1 hour).
    """
    interval = settings.guardian_poll_interval_seconds
    logger.info(
        "guardian_loop_started",
        tenant_id=tenant_id,
        workflow_count=len(workflow_ids),
        interval_seconds=interval,
    )

    while True:
        for wf_id in workflow_ids:
            await run_guardian_check(tenant_id, wf_id)
        await asyncio.sleep(interval)
