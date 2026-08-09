"""
Citizen AI Engine — Application Schemas.

Layer:
    Core → Schemas → Applications

Responsibility:
    Data contracts for application preparation, verification, and
    submission assistance. Applications are NEVER auto-submitted.
    The workflow pauses for user confirmation, OTP, CAPTCHA, or
    any government security mechanism.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import HumanInterventionType


class ApplicationField(BaseModel):
    """A single field in an application form."""

    field_name: str
    field_label: str
    value: Any | None = None
    source: str | None = Field(
        default=None, description="Where the value came from (e.g., 'aadhaar_ocr', 'user_input')"
    )
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_required: bool = True
    is_filled: bool = False
    needs_review: bool = False


class ApplicationDraft(BaseModel):
    """A prepared application draft ready for user review."""

    application_id: str
    scheme_id: str
    scheme_name: str
    fields: list[ApplicationField] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    documents_attached: list[str] = Field(default_factory=list)
    documents_missing: list[str] = Field(default_factory=list)
    is_complete: bool = False
    warnings: list[str] = Field(default_factory=list)
    preview_summary: str | None = Field(
        default=None, description="Human-readable summary for citizen review"
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)


class VerificationRequest(BaseModel):
    """A request for human verification before submission."""

    application_id: str
    intervention_type: HumanInterventionType
    message: str = Field(description="What the citizen needs to do")
    data_to_review: dict[str, Any] = Field(
        default_factory=dict,
        description="Application data the citizen should verify",
    )
    deadline: datetime | None = None


class ApplicationPrepareRequest(BaseModel):
    """Request to prepare an application for a scheme."""

    scheme_id: str
    citizen_data: dict[str, Any] = Field(default_factory=dict)
    document_ids: list[str] = Field(default_factory=list)


class ApplicationPrepareResponse(BaseModel):
    """Response from application preparation."""

    draft: ApplicationDraft
    verification_required: VerificationRequest | None = None
    processing_time_ms: float | None = None
