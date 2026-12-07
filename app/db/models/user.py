"""User, StudentProfile, EducationRecord, and StudentDocument MongoDB models."""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, field_validator, model_validator

from app.db.models.base import (
    FieldProvenance,
    MongoBaseModel,
    PyObjectId,
    SourceType,
    VerificationStatus,
)

_MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
_MASKED_AADHAAR_RE = re.compile(r"^XXXX-XXXX-\d{4}$")
_PINCODE_RE = re.compile(r"^[1-9]\d{5}$")


class Gender(StrEnum):
    MALE = "Male"
    FEMALE = "Female"
    OTHER = "Other"


class SocialCategory(StrEnum):
    OPEN = "Open"
    GENERAL = "General"
    SEBC = "SEBC"
    EWS = "EWS"
    OBC = "OBC"
    SC = "SC"
    ST = "ST"


class MaritalStatus(StrEnum):
    UNMARRIED = "Unmarried"
    MARRIED = "Married"
    OTHER = "Other"


class AdmissionType(StrEnum):
    CAP = "CAP"
    DTE_CENTRALIZED = "DTE_Centralized"
    LATERAL_ENTRY = "Lateral_Entry"
    MANAGEMENT_QUOTA = "Management_Quota"
    OTHER = "Other"


class StudyMode(StrEnum):
    REGULAR = "Regular"
    DISTANCE = "Distance"
    PART_TIME = "Part_Time"
    VIRTUAL = "Virtual"


class HostelStatus(StrEnum):
    HOSTELLER = "Hosteller"
    DAY_SCHOLAR = "Day_Scholar"


class User(MongoBaseModel):
    """Registered user account (`users` collection)."""

    external_user_id: str = Field(min_length=2, max_length=128)
    email: str | None = Field(default=None, max_length=254)
    phone_hash: str | None = Field(default=None, max_length=128)
    auth_provider: str = Field(default="supabase", max_length=64)
    role: str = Field(default="student", max_length=32)
    is_active: bool = True


class StudentProfile(MongoBaseModel):
    """Reusable citizen & student profile (`student_profiles` collection)."""

    user_id: PyObjectId
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: date
    age: int | None = Field(default=None, ge=0, le=120)
    gender: Gender
    mobile_number: str | None = None
    email: str | None = Field(default=None, max_length=254)
    preferred_language: str = Field(default="en", max_length=16)
    aadhaar_number_masked: str | None = None
    father_or_guardian_name: str | None = Field(default=None, max_length=120)
    mother_name: str | None = Field(default=None, max_length=120)
    full_address: str | None = Field(default=None, max_length=400)
    village_or_city: str | None = Field(default=None, max_length=100)
    taluka_or_tehsil: str | None = Field(default=None, max_length=100)
    district: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    pincode: str | None = None
    area_type: str | None = Field(default=None, max_length=32)
    domicile_state: str | None = Field(default=None, max_length=80)
    category: SocialCategory | None = None
    minority_community: str | None = Field(default=None, max_length=64)
    marital_status: MaritalStatus | None = None
    occupation: str | None = Field(default=None, max_length=120)
    personal_annual_income: float | None = Field(default=None, ge=0.0)
    annual_family_income: float | None = Field(default=None, ge=0.0)
    bpl_card_holder: bool | None = None
    ration_card_type: str | None = Field(default=None, max_length=32)
    highest_qualification: str | None = Field(default=None, max_length=100)
    is_student: bool = True
    current_course_name: str | None = Field(default=None, max_length=160)
    institution_name: str | None = Field(default=None, max_length=200)
    first_generation_learner: bool | None = None
    sibling_beneficiary_count: int | None = Field(default=None, ge=0, le=10)
    disability_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    udid_number: str | None = Field(default=None, max_length=64)
    hostel_status: HostelStatus | None = None
    bank_account_aadhaar_seeded: bool | None = None
    bank_ifsc: str | None = None
    receiving_other_scholarship: bool | None = None
    tags: list[str] = Field(default_factory=list)
    field_provenance: dict[str, FieldProvenance] = Field(default_factory=dict)

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: str | None) -> str | None:
        if v is None:
            return v
        cleaned = v.strip()
        if not _PINCODE_RE.match(cleaned):
            raise ValueError("pincode must be a valid 6-digit Indian PIN code")
        return cleaned

    @model_validator(mode="after")
    def compute_age_if_missing(self) -> StudentProfile:
        if self.age is None and self.date_of_birth is not None:
            today = date.today()
            self.age = (
                today.year
                - self.date_of_birth.year
                - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
            )
        return self

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob_in_past(cls, v: date) -> date:
        if v >= date.today():
            raise ValueError("date_of_birth must be in the past")
        if v.year < 1950:
            raise ValueError("date_of_birth year is out of valid range")
        return v

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str | None) -> str | None:
        if v is None:
            return v
        cleaned = re.sub(r"^\+91[\s-]?|\s+", "", v)
        if not _MOBILE_RE.match(cleaned):
            raise ValueError("mobile_number must be a valid 10-digit Indian mobile number")
        return cleaned

    @field_validator("bank_ifsc")
    @classmethod
    def validate_ifsc(cls, v: str | None) -> str | None:
        if v is None:
            return v
        upper = v.strip().upper()
        if not _IFSC_RE.match(upper):
            raise ValueError("bank_ifsc must match standard 11-character IFSC format")
        return upper

    @field_validator("aadhaar_number_masked")
    @classmethod
    def validate_masked_aadhaar(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _MASKED_AADHAAR_RE.match(v):
            raise ValueError("aadhaar_number_masked must be masked as XXXX-XXXX-NNNN")
        return v

    @field_validator("tags")
    @classmethod
    def deduplicate_tags(cls, v: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for tag in v:
            norm = tag.strip().lower()
            if norm and norm not in seen:
                seen.add(norm)
                deduped.append(norm)
        return deduped

    @model_validator(mode="after")
    def validate_voice_confidence_gate(self) -> StudentProfile:
        """Ensure unconfirmed low-confidence voice extractions are flagged."""
        for field_name, prov in self.field_provenance.items():
            if (
                prov.source_type == SourceType.USER_VOICE
                and prov.confidence_score < 0.80
                and prov.user_confirmed
            ):
                raise ValueError(
                    f"Field '{field_name}' with low voice confidence ({prov.confidence_score}) "
                    "must remain pending_confirmation until explicitly verified"
                )
            if (
                prov.source_type == SourceType.USER_VOICE
                and not prov.user_confirmed
                and prov.verification_status == VerificationStatus.USER_CONFIRMED
            ):
                raise ValueError(
                    f"Field '{field_name}' cannot have USER_CONFIRMED status when user_confirmed=False"
                )
        return self


class EducationRecord(MongoBaseModel):
    """Student academic history and current enrollment (`education_records` collection)."""

    student_id: PyObjectId
    level: str = Field(min_length=2, max_length=64)
    institution_name: str = Field(min_length=2, max_length=200)
    board_or_university: str | None = Field(default=None, max_length=200)
    course_name: str = Field(min_length=2, max_length=160)
    year_of_study: int | None = Field(default=None, ge=1, le=6)
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    admission_type: AdmissionType | None = None
    cap_round_id: str | None = Field(default=None, max_length=64)
    study_mode: StudyMode = StudyMode.REGULAR
    aicte_approved: bool | None = None
    percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    attendance_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    education_gap_years: int = Field(default=0, ge=0, le=20)
    is_current: bool = True


class StudentDocument(MongoBaseModel):
    """Uploaded/fetched supporting document metadata (`student_documents` collection)."""

    student_id: PyObjectId
    doc_type: str = Field(min_length=2, max_length=100)
    storage_ref: str = Field(min_length=3, max_length=512)
    file_hash_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    mime_type: str = Field(default="application/pdf", max_length=100)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    issuing_authority: str | None = Field(default=None, max_length=160)
    valid_until: datetime | None = None
