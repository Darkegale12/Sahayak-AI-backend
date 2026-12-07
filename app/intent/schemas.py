"""
Sahayak AI Engine — Strict Pydantic Schemas for Intent Discovery & Handoff.

Responsibility:
    Defines request/response contracts between the Frontend TypeScript search bar,
    the Intent & Guardrail layer, MongoDB Citizen Context, and Teammate modules
    (Eligibility Engine, Form Auto-Fill, Document Vault, Application Tracker).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.intent.constants import GuardrailCode, IntentType, TargetModule


class IntentResolveRequest(BaseModel):
    """Incoming query payload from the Frontend TypeScript search/chat bar."""

    query: str = Field(..., description="Raw user input in English, Hindi, Marathi, or Hinglish.")
    user_id: Optional[str] = Field(
        default=None,
        description="Optional authenticated citizen user_id in MongoDB (null for guest/zero-data mode).",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Optional multi-turn conversation session ID.",
    )
    preferred_language: str = Field(
        default="en",
        description="Preferred response language code ('en', 'hi', 'mr').",
    )


class GuardrailVerdict(BaseModel):
    """Result of the 5-layer pre-LLM safety, compliance, and domain guardrail."""

    allowed: bool
    code: GuardrailCode
    redacted_query: str
    detected_language: str = "en"
    pii_redacted_types: List[str] = Field(default_factory=list)
    user_feedback: Optional[str] = None


class SchemeCandidateMatch(BaseModel):
    """A matched government scheme from the MongoDB catalog."""

    scheme_id: str
    name: str
    short_name: str = ""
    category: str = ""
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    matched_via: str = Field(
        default="hybrid",
        description="How the scheme was matched ('alias', 'local_embedding', 'gemini_embedding', 'indic_tfidf').",
    )


class CitizenReadinessSnapshot(BaseModel):
    """MongoDB-derived snapshot of what we already know about this citizen."""

    user_found: bool = False
    user_id: Optional[str] = None
    citizen_name: Optional[str] = None
    verified_documents: List[str] = Field(default_factory=list)
    pending_applications_count: int = 0
    pending_applications: List[Dict[str, Any]] = Field(default_factory=list)
    missing_documents_for_target: List[str] = Field(default_factory=list)
    missing_profile_fields_for_target: List[str] = Field(default_factory=list)
    ready_to_autofill: bool = False


class DownstreamHandoffAction(BaseModel):
    """Structured routing instruction for the Frontend & Teammate Backend Services."""

    target_module: TargetModule
    endpoint_hint: str = Field(
        default="",
        description="Suggested backend REST endpoint to invoke next (e.g. POST /api/v1/sahayak/applications/draft).",
    )
    http_method: str = "POST"
    matched_scheme_id: Optional[str] = None
    payload_template: Dict[str, Any] = Field(default_factory=dict)
    requires_login: bool = False
    requires_missing_docs: bool = False


class OrchestratorStepResult(BaseModel):
    """Single official Indian scheme workflow step executed by `MainOrchestratorAgent`."""

    step_number: int
    title: str
    status: str = "DONE"
    detail: str


class OrchestratorExecutionResult(BaseModel):
    """Execution summary returned by Google ADK `MainOrchestratorAgent`."""

    agent_name: str = "MainOrchestratorAgent"
    runtime: str = "google_adk"
    scheme_id: str
    scheme_name: str
    portal: str
    reference_id: str
    overall_status: str = "ALL_STEPS_DONE"
    steps_completed: List[OrchestratorStepResult] = Field(default_factory=list)
    final_message: str


class IntentResolveResponse(BaseModel):
    """Complete, deterministic + LLM-grounded response returned to the Frontend."""

    query_id: str
    session_id: str
    intent: IntentType
    confidence: float = Field(..., ge=0.0, le=1.0)
    guardrail: GuardrailVerdict
    assistant_message: str = Field(
        ...,
        description="Concise, helpful citizen-facing answer or prompt grounded in MongoDB data.",
    )
    matched_schemes: List[SchemeCandidateMatch] = Field(default_factory=list)
    citizen_context: CitizenReadinessSnapshot = Field(default_factory=CitizenReadinessSnapshot)
    handoff: DownstreamHandoffAction
    orchestrator_execution: Optional[OrchestratorExecutionResult] = Field(
        default=None,
        description="Populated when Google ADK `MainOrchestratorAgent` executes a supported scheme workflow.",
    )
    follow_up_questions: List[str] = Field(default_factory=list)
    resolution_engine: str = Field(
        default="hybrid_deterministic",
        description="Indicates whether 'gemini_agent' or 'deterministic_fallback' produced the final output.",
    )
