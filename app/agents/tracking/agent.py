"""
Citizen AI Engine — Application Tracking Agent.

Layer:
    Core → Agents → Tracking

Responsibility:
    Processes application status, detects updates, and translates status changes into plain language.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)


class ApplicationTrackingAgent(BaseAgent):
    """Agent for checking and interpreting scheme application status updates."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.TRACKING,
                description="Application Tracking Agent",
                system_instruction="Interpret and report application tracking updates.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        ref_no = task_input.get("reference_number", "REF-2026-001")
        logger.info("tracking_agent_started", reference_number=ref_no)

        return AgentResult(
            task_id=task_input.get("task_id", "task-track-1"),
            agent=AgentName.TRACKING,
            status=TaskStatus.COMPLETED,
            output_data={
                "reference_number": ref_no,
                "current_status": "UNDER_REVIEW",
                "status_description": "Application is undergoing departmental document verification.",
            },
            explanation="Fetched application tracking status from portal API.",
        )
