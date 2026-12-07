"""Application and ApplicationStatusHistory MongoDB models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.db.models.base import MongoBaseModel, PyObjectId, SourceType, utc_now


class ApplicationFieldValue(BaseModel):
    """Embedded field value inside an application."""

    canonical_field: str
    value: Any = None
    source_type: SourceType = SourceType.USER_MANUAL
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    user_confirmed: bool = False


class WorkflowStep(BaseModel):
    """Embedded workflow step inside an application."""

    step_name: str
    status: str = "pending"
    updated_at: datetime = Field(default_factory=utc_now)


class Application(MongoBaseModel):
    """Independent scholarship application with immutable profile snapshot (`applications`)."""

    application_code: str = Field(min_length=4, max_length=80)
    user_id: PyObjectId
    student_id: PyObjectId
    scheme_id: PyObjectId
    scheme_version_id: PyObjectId
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    status: str = Field(default="DRAFT", max_length=64)
    submitted_profile_snapshot: dict[str, Any] = Field(default_factory=dict)
    field_values: list[ApplicationFieldValue] = Field(default_factory=list)
    workflow_steps: list[WorkflowStep] = Field(default_factory=list)
    attached_document_ids: list[PyObjectId] = Field(default_factory=list)
    submitted_at: datetime | None = None


class ApplicationStatusHistory(MongoBaseModel):
    """Append-only status transition log (`application_status_history`)."""

    application_id: PyObjectId
    previous_status: str | None = None
    new_status: str = Field(min_length=2, max_length=64)
    stage_actor: str = Field(default="system", max_length=64)
    remarks: str | None = Field(default=None, max_length=500)
    changed_at: datetime = Field(default_factory=utc_now)
