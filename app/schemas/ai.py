"""
Citizen AI Engine — AI API Schemas.

Layer:
    Core → Schemas → AI

Responsibility:
    Request/response models for the primary AI conversation and
    workflow execution endpoints. These are the contracts exposed
    to the Core Backend (Java/Spring Boot) via REST.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import HumanInterventionType, TaskStatus


# ── Chat Endpoint ─────────────────────────────────────────────


class ChatMessage(BaseModel):
    """A single message in the conversation."""

    role: str = Field(description="'user' or 'assistant'")
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ChatRequest(BaseModel):
    """Request to the /api/v1/ai/chat endpoint."""

    message: str = Field(description="Citizen's natural language input")
    user_id: str | None = Field(default=None, description="Authenticated citizen ID")
    session_id: str | None = Field(default=None, description="Existing conversation session")
    context: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional context (profile data, preferences)",
    )


class ChatResponse(BaseModel):
    """Response from the /api/v1/ai/chat endpoint."""

    session_id: str
    message: str = Field(description="AI assistant's response text")
    workflow_id: str | None = Field(default=None)
    status: TaskStatus = TaskStatus.COMPLETED
    requires_intervention: HumanInterventionType | None = Field(default=None)
    intervention_message: str | None = Field(default=None)
    data: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured data (scheme recommendations, eligibility, etc.)",
    )
    sources: list[str] = Field(
        default_factory=list, description="Authoritative sources referenced"
    )


# ── Execute Endpoint ──────────────────────────────────────────


class ExecuteRequest(BaseModel):
    """Request to the /api/v1/ai/execute endpoint for direct workflow execution."""

    workflow_type: str = Field(description="Workflow to execute (e.g., 'scheme_recommendation')")
    user_id: str | None = None
    input_data: dict[str, Any] = Field(default_factory=dict)


class ExecuteResponse(BaseModel):
    """Response from the /api/v1/ai/execute endpoint."""

    workflow_id: str
    status: TaskStatus
    results: dict[str, Any] = Field(default_factory=dict)
    requires_intervention: HumanInterventionType | None = None
    intervention_message: str | None = None
