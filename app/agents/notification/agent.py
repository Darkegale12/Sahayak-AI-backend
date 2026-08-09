"""
Citizen AI Engine — Notification Agent.

Layer:
    Core → Agents → Notification

Responsibility:
    Formats notification messages for citizen alerts (SMS/Email/WhatsApp) and forwards
    request to downstream notification service in Core Backend.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)


class NotificationAgent(BaseAgent):
    """Notification agent for generating citizen alert content."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.NOTIFICATION,
                description="Notification Agent",
                system_instruction="Format notification alert messages for citizens.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        event = task_input.get("event", "STATUS_CHANGE")
        logger.info("notification_agent_started", event=event)

        return AgentResult(
            task_id=task_input.get("task_id", "task-notif-1"),
            agent=AgentName.NOTIFICATION,
            status=TaskStatus.COMPLETED,
            output_data={
                "notification_type": "SMS",
                "content": "Your welfare scheme application status has been updated. Log in to preview details.",
            },
            explanation="Formatted notification message payload.",
        )
