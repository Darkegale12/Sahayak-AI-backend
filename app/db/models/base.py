"""Base types, enums, and provenance models for MongoDB collections."""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Annotated, Any

from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _validate_object_id(value: Any) -> str:
    """Validate and normalize a MongoDB ObjectId to its 24-char hex string."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str) and ObjectId.is_valid(value):
        return value
    raise ValueError(f"Invalid MongoDB ObjectId: {value!r}")


PyObjectId = Annotated[str, BeforeValidator(_validate_object_id)]


def new_object_id() -> str:
    """Generate a new 24-character hex ObjectId string."""
    return str(ObjectId())


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


class SourceType(StrEnum):
    """Provenance of a student or application field value."""

    USER_VOICE = "user_voice"
    USER_MANUAL = "user_manual"
    DOCUMENT_EXTRACTION = "document_extraction"
    APPROVED_EXTERNAL_SOURCE = "approved_external_source"
    SYSTEM_GENERATED = "system_generated"


class VerificationStatus(StrEnum):
    """Verification state for extracted or user-provided data."""

    UNVERIFIED = "unverified"
    PENDING_CONFIRMATION = "pending_confirmation"
    USER_CONFIRMED = "user_confirmed"
    DOCUMENT_VERIFIED = "document_verified"
    REJECTED = "rejected"


class FieldProvenance(BaseModel):
    """Tracks origin, Whisper/NLP confidence, and user confirmation per field."""

    source_type: SourceType
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    user_confirmed: bool = False
    session_id: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class MongoBaseModel(BaseModel):
    """Base Pydantic model for MongoDB documents."""

    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra="forbid",
    )

    id: PyObjectId = Field(default_factory=new_object_id, alias="_id")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def to_mongo(self) -> dict[str, Any]:
        """Serialize model to a MongoDB-ready dict with ObjectId `_id`."""
        data = self.model_dump(by_alias=True)
        if "_id" in data and isinstance(data["_id"], str):
            data["_id"] = ObjectId(data["_id"])
        for k, v in list(data.items()):
            if isinstance(v, date) and not isinstance(v, datetime):
                data[k] = datetime(v.year, v.month, v.day, tzinfo=timezone.utc)
        return data
