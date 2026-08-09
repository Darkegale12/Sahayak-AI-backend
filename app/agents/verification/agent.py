"""
Citizen AI Engine — Verification & Human Checkpoint Agent.

Layer:
    Core → Agents → Verification

Responsibility:
    Presents application preview to citizen, detects data discrepancies, and stops the workflow
    when human verification (OTP, CAPTCHA, explicit approval) is required.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, HumanInterventionType, TaskStatus

logger = get_logger(__name__)


class VerificationAgent(BaseAgent):
    """Agent for enforcing human-in-the-loop verification checkpoints."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.VERIFICATION,
                description="Verification Agent",
                system_instruction="Coordinate human verification and citizen consent checkpoints.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        app_id = task_input.get("application_id", "APP-001")
        logger.info("verification_checkpoint_started", application_id=app_id)

        return AgentResult(
            task_id=task_input.get("task_id", "task-verif-1"),
            agent=AgentName.VERIFICATION,
            status=TaskStatus.REQUIRES_USER_ACTION,
            requires_intervention=HumanInterventionType.REQUIRES_USER_CONFIRMATION,
            intervention_message="Please review the application preview and provide explicit confirmation to proceed.",
            output_data={"application_id": app_id, "confirmed": False},
            explanation="Workflow paused at Human-in-the-loop checkpoint for citizen approval.",
        )
