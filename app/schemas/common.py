"""
Citizen AI Engine — Common Schemas.

Layer:
    Core → Schemas → Common

Responsibility:
    Foundational data contracts shared across all agents and services.
    These models define the universal language for inter-agent
    communication, workflow state tracking, and error reporting.

    Agents must NOT communicate via arbitrary free-text. They use
    these typed models to pass structured context.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────


class AgentName(StrEnum):
    """Registry of all specialized agents in the system."""

    ORCHESTRATOR = "orchestrator"
    SCHEME = "scheme_recommendation"
    DOCUMENT = "document_intelligence"
    PROFILE = "citizen_profile"
    ELIGIBILITY = "eligibility"
    APPLICATION = "application_generation"
    VERIFICATION = "verification"
    SUBMISSION = "submission_assistance"
    TRACKING = "application_tracking"
    NOTIFICATION = "notification"


class TaskStatus(StrEnum):
    """Execution status for individual agent tasks."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    REQUIRES_USER_ACTION = "requires_user_action"
    REQUIRES_HUMAN_REVIEW = "requires_human_review"
    RETRY_PENDING = "retry_pending"


class HumanInterventionType(StrEnum):
    """Types of human-in-the-loop interventions the system may require."""

    REQUIRES_USER_CONFIRMATION = "requires_user_confirmation"
    REQUIRES_OTP = "requires_otp"
    REQUIRES_CAPTCHA = "requires_captcha"
    REQUIRES_DOCUMENT = "requires_document"
    REQUIRES_HUMAN_REVIEW = "requires_human_review"
    REQUIRES_CONSENT = "requires_consent"


class EligibilityVerdict(StrEnum):
    """Deterministic eligibility classification — NOT LLM opinion."""

    LIKELY_ELIGIBLE = "likely_eligible"
    NOT_ELIGIBLE = "not_eligible"
    INSUFFICIENT_INFORMATION = "insufficient_information"
    REQUIRES_HUMAN_REVIEW = "requires_human_review"


# ── Core Models ───────────────────────────────────────────────


class AgentContext(BaseModel):
    """Shared context passed between agents during workflow execution.

    Carries citizen information, conversation history references,
    and accumulated results from prior agent steps.
    """

    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    workflow_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str | None = Field(default=None, description="Citizen user ID from Core Backend")
    session_id: str | None = Field(default=None, description="Conversation session ID")
    citizen_profile: dict[str, Any] = Field(default_factory=dict)
    accumulated_results: dict[str, Any] = Field(
        default_factory=dict,
        description="Results from previously executed agents in this workflow",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AgentTask(BaseModel):
    """A unit of work assigned to a specialized agent."""

    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    agent: AgentName
    action: str = Field(description="Specific action the agent should perform")
    input_data: dict[str, Any] = Field(default_factory=dict)
    context: AgentContext
    priority: int = Field(default=0, ge=0, le=10)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AgentResult(BaseModel):
    """Structured output from an agent execution."""

    task_id: str
    agent: AgentName
    status: TaskStatus
    output_data: dict[str, Any] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    explanation: str | None = Field(
        default=None, description="Human-readable explanation of what the agent did"
    )
    sources: list[str] = Field(
        default_factory=list, description="Authoritative sources backing this result"
    )
    requires_intervention: HumanInterventionType | None = Field(default=None)
    intervention_message: str | None = Field(default=None)
    error: AgentError | None = Field(default=None)
    execution_time_ms: float | None = Field(default=None)
    token_usage: dict[str, int] | None = Field(default=None)
    completed_at: datetime = Field(default_factory=datetime.utcnow)


class AgentError(BaseModel):
    """Structured error from an agent execution."""

    code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human-readable error description")
    agent: AgentName | None = None
    recoverable: bool = Field(default=False)
    details: dict[str, Any] = Field(default_factory=dict)


class WorkflowState(BaseModel):
    """Tracks the current state of a multi-agent workflow execution."""

    workflow_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request_id: str
    current_phase: str
    status: TaskStatus = TaskStatus.PENDING
    context: AgentContext
    completed_steps: list[str] = Field(default_factory=list)
    pending_steps: list[str] = Field(default_factory=list)
    results: dict[str, AgentResult] = Field(default_factory=dict)
    requires_intervention: HumanInterventionType | None = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TrackingUpdate(BaseModel):
    """Status update for an application being tracked."""

    application_id: str
    previous_status: str | None = None
    current_status: str
    status_description: str
    action_required: str | None = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)
