"""
Citizen AI Engine — Submission Assistance Agent.

Layer:
    Core → Agents → Submission

Responsibility:
    Prepares payload and coordinates downstream submission via Core Backend.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)


class SubmissionAssistanceAgent(BaseAgent):
    """Submission assistance agent coordinating payload handover to backend."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.SUBMISSION,
                description="Submission Assistance Agent",
                system_instruction="Prepare verified payload for submission.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        app_id = task_input.get("application_id", "APP-001")
        logger.info("submission_assistance_started", application_id=app_id)

        return AgentResult(
            task_id=task_input.get("task_id", "task-sub-1"),
            agent=AgentName.SUBMISSION,
            status=TaskStatus.COMPLETED,
            output_data={"application_id": app_id, "reference_number": f"REF-2026-{app_id}"},
            explanation="Application payload handed over to Core Backend for submission.",
        )
