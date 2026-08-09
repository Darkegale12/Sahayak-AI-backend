"""
Citizen AI Engine — Primary AI Service.

Layer:
    Core → Services → AI

Responsibility:
    High-level business service orchestrating conversational AI chats and workflow executions.
    Binds agents, session state, and dependencies.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.agents.orchestrator.agent import MasterOrchestratorAgent
from app.observability.logging import get_logger
from app.schemas.ai import ChatRequest, ChatResponse
from app.schemas.common import AgentContext, TaskStatus
from app.workflows.engine import WorkflowEngine

logger = get_logger(__name__)


class AIService:
    """Core service managing conversational AI sessions and workflow routing."""

    def __init__(self, orchestrator: MasterOrchestratorAgent, workflow_engine: WorkflowEngine) -> None:
        self._orchestrator = orchestrator
        self._workflows = workflow_engine

    async def handle_chat(self, request: ChatRequest) -> ChatResponse:
        """Handle citizen natural language input."""
        session_id = request.session_id or f"session-{uuid.uuid4()}"
        request_id = f"req-{uuid.uuid4()}"

        context = AgentContext(
            request_id=request_id,
            session_id=session_id,
            user_id=request.user_id,
            citizen_profile=request.context,
        )

        logger.info("ai_service_chat_received", session_id=session_id, message=request.message)

        # Delegate execution to master orchestrator agent
        result = await self._orchestrator.execute({"message": request.message}, context)

        return ChatResponse(
            session_id=session_id,
            message=result.explanation or "Parsed request successfully.",
            status=result.status,
            data=result.output_data,
            sources=result.sources,
        )
