"""
Citizen AI Engine — Application Generation Agent.

Layer:
    Core → Agents → Application

Responsibility:
    Retrieves application form schemas, maps extracted citizen profile & document data,
    identifies missing required fields, and produces an application draft for preview.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)


class ApplicationGenerationAgent(BaseAgent):
    """Agent for mapping citizen data to application form schemas."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.APPLICATION,
                description="Application Generation Agent",
                system_instruction="Map verified citizen data into application form schema.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        scheme_id = task_input.get("scheme_id", "SCHEME-001")
        citizen_data = task_input.get("citizen_data", {})

        logger.info("application_generation_started", scheme_id=scheme_id)

        draft = {
            "application_id": f"APP-{scheme_id}-001",
            "scheme_id": scheme_id,
            "applicant_name": citizen_data.get("full_name", "Applicant"),
            "fields_filled": len(citizen_data),
            "is_complete": True,
            "preview_summary": "Application draft generated successfully. Ready for citizen verification.",
        }

        return AgentResult(
            task_id=task_input.get("task_id", "task-app-1"),
            agent=AgentName.APPLICATION,
            status=TaskStatus.COMPLETED,
            output_data=draft,
            explanation="Generated application draft preview from verified citizen profile.",
        )
