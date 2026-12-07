"""Scholarship sources, schemes, versions, canonical fields, and requirements."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.db.models.base import MongoBaseModel, PyObjectId, utc_now


class RequirementStatus(StrEnum):
    MANDATORY = "mandatory"
    OPTIONAL = "optional"
    CONDITIONAL = "conditional"


class ScholarshipSource(MongoBaseModel):
    """Government authority or application portal (`scholarship_sources` collection)."""

    source_code: str = Field(min_length=2, max_length=64)
    authority_name: str = Field(min_length=2, max_length=200)
    portal_name: str = Field(min_length=2, max_length=160)
    base_url: str = Field(min_length=8, max_length=512)
    is_application_portal: bool = True
    scraping_allowed: bool = True
    notes: str | None = None


class ScholarshipScheme(MongoBaseModel):
    """Master scholarship scheme (`scholarship_schemes` collection)."""

    scheme_code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=3, max_length=240)
    short_name: str = Field(min_length=2, max_length=100)
    owner_source_id: PyObjectId
    info_source_id: PyObjectId
    application_portal_id: PyObjectId
    category: str = Field(default="Education", max_length=80)
    level: str = Field(default="Central", max_length=40)
    state: str = Field(default="All India", max_length=80)
    benefit_summary: str = Field(min_length=5, max_length=500)
    is_active: bool = True


class RequiredDocumentSpec(BaseModel):
    """Document requirement inside a scheme version."""

    doc_type: str
    mandatory: bool = True
    conditional_note: str | None = None
    digilocker_fetchable: bool = False


class SchemeVersion(MongoBaseModel):
    """Academic-year-scoped scheme rules and metadata (`scheme_versions` collection)."""

    scheme_id: PyObjectId
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    eligibility_rules: dict[str, Any] = Field(default_factory=dict)
    required_documents: list[RequiredDocumentSpec] = Field(default_factory=list)
    verification_stages: list[str] = Field(default_factory=list)
    source_url: str = Field(min_length=8, max_length=512)
    page_title: str = Field(min_length=2, max_length=240)
    retrieved_at: datetime = Field(default_factory=utc_now)
    retrieval_method: str = Field(default="official_documentation", max_length=64)
    verification_status: str = Field(default="verified_public_guidelines", max_length=64)
    limitations: str | None = None


class FieldDefinition(MongoBaseModel):
    """Canonical field dictionary entry (`field_definitions` collection)."""

    canonical_name: str = Field(min_length=2, max_length=100)
    display_label: str = Field(min_length=2, max_length=160)
    data_type: str = Field(min_length=2, max_length=40)
    validation_rules: dict[str, Any] = Field(default_factory=dict)
    allowed_values: list[str] = Field(default_factory=list)
    is_common: bool = True
    sensitive: bool = False


class SchemeFieldRequirement(MongoBaseModel):
    """Maps a canonical field to a scheme version (`scheme_field_requirements` collection)."""

    scheme_version_id: PyObjectId
    field_definition_id: PyObjectId
    canonical_name: str = Field(min_length=2, max_length=100)
    portal_label: str = Field(min_length=2, max_length=160)
    requirement_status: RequirementStatus = RequirementStatus.MANDATORY
    condition_expr: str | None = None
    supporting_doc_type: str | None = None
    publicly_verified: bool = True
    source_reference: str | None = None
