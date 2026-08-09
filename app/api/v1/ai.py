"""
Citizen AI Engine — AI Conversation & Execution Endpoints.

Layer:
    Core → API → v1 → AI

Endpoints:
    POST /api/v1/ai/chat
    POST /api/v1/ai/execute
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_ai_service
from app.schemas.ai import ChatRequest, ChatResponse, ExecuteRequest, ExecuteResponse
from app.schemas.common import TaskStatus
from app.services.ai_service import AIService

ai_router = APIRouter(prefix="/ai", tags=["AI Engine"])


@ai_router.post("/chat", response_model=ChatResponse)
async def chat_with_ai(
    request: ChatRequest,
    ai_service: AIService = Depends(get_ai_service),
) -> ChatResponse:
    """Primary natural language chat endpoint for citizen assistance."""
    return await ai_service.handle_chat(request)


@ai_router.post("/execute", response_model=ExecuteResponse)
async def execute_workflow(request: ExecuteRequest) -> ExecuteResponse:
    """Direct workflow execution endpoint."""
    return ExecuteResponse(
        workflow_id="wf-direct-001",
        status=TaskStatus.COMPLETED,
        results={"workflow_type": request.workflow_type, "status": "executed"},
    )
