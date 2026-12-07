"""Interaction, Whisper transcription, and NLP extraction MongoDB models."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from app.db.models.base import (
    MongoBaseModel,
    PyObjectId,
    SourceType,
    VerificationStatus,
    utc_now,
)


def _default_session_expiry() -> datetime:
    return utc_now() + timedelta(days=30)


class Session(MongoBaseModel):
    """User interaction session (`sessions` collection)."""

    session_id: str = Field(min_length=4, max_length=128)
    user_id: PyObjectId
    channel: str = Field(default="text", max_length=32)
    language: str = Field(default="en", max_length=16)
    active_scheme_id: PyObjectId | None = None
    status: str = Field(default="active", max_length=32)
    expires_at: datetime = Field(default_factory=_default_session_expiry)


class WhisperMetadata(BaseModel):
    """Metadata from future Whisper speech-to-text transcription."""

    model_name: str = "whisper-large-v3"
    detected_language: str | None = None
    audio_duration_seconds: float | None = Field(default=None, ge=0.0)
    avg_logprob: float | None = None


class SessionMessage(MongoBaseModel):
    """Ordered turn message inside a session (`session_messages` collection)."""

    session_id: str = Field(min_length=4, max_length=128)
    turn_index: int = Field(ge=0)
    role: str = Field(pattern=r"^(user|assistant|system)$")
    redacted_text: str = Field(min_length=1)
    whisper_metadata: WhisperMetadata | None = None


class ExtractionLog(MongoBaseModel):
    """Audits every Whisper/NLP-extracted field (`extraction_logs` collection)."""

    session_id: str = Field(min_length=4, max_length=128)
    message_id: PyObjectId | None = None
    user_id: PyObjectId
    canonical_field: str = Field(min_length=2, max_length=100)
    extracted_value: Any
    source_type: SourceType = SourceType.USER_VOICE
    confidence_score: float = Field(ge=0.0, le=1.0)
    verification_status: VerificationStatus = VerificationStatus.PENDING_CONFIRMATION
    user_confirmed: bool = False
