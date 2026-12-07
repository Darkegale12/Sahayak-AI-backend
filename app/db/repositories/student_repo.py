"""Repository for users, student_profiles, education_records, and student_documents."""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.db.connection import MongoDatabaseConnection
from app.db.models.base import FieldProvenance, SourceType, VerificationStatus, utc_now
from app.db.models.user import EducationRecord, StudentDocument, StudentProfile, User


class ReferenceNotFoundError(ValueError):
    """Raised when a referenced parent document does not exist."""


class StudentRepository:
    """Data-access layer for student identity, reusable profile, education, and documents."""

    def __init__(self, conn: MongoDatabaseConnection) -> None:
        self.conn = conn
        self.users = conn.collection("users")
        self.profiles = conn.collection("student_profiles")
        self.education = conn.collection("education_records")
        self.documents = conn.collection("student_documents")

    def create_user(self, user: User) -> User:
        self.users.insert_one(user.to_mongo())
        return user

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return self.users.find_one({"_id": ObjectId(user_id)})

    def create_profile(self, profile: StudentProfile) -> StudentProfile:
        if not self.users.find_one({"_id": ObjectId(profile.user_id)}):
            raise ReferenceNotFoundError(f"User '{profile.user_id}' does not exist")
        self.profiles.insert_one(profile.to_mongo())
        return profile

    def get_profile_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        return self.profiles.find_one({"user_id": user_id})

    def get_profile_by_id(self, student_id: str) -> dict[str, Any] | None:
        return self.profiles.find_one({"_id": ObjectId(student_id)})

    def update_profile_fields(
        self,
        student_id: str,
        updates: dict[str, Any],
        provenance: dict[str, FieldProvenance] | None = None,
    ) -> dict[str, Any]:
        existing = self.get_profile_by_id(student_id)
        if not existing:
            raise ReferenceNotFoundError(f"StudentProfile '{student_id}' does not exist")

        merged = dict(existing)
        merged.update(updates)
        if provenance:
            existing_prov = dict(existing.get("field_provenance") or {})
            for k, v in provenance.items():
                existing_prov[k] = v.model_dump()
            merged["field_provenance"] = existing_prov
        merged["updated_at"] = utc_now()

        # Re-validate full model before persisting
        validated = StudentProfile.model_validate(merged)
        self.profiles.update_one(
            {"_id": ObjectId(student_id)},
            {"$set": validated.to_mongo()},
        )
        return validated.model_dump(by_alias=True)

    def add_tags(self, student_id: str, new_tags: list[str]) -> list[str]:
        existing = self.get_profile_by_id(student_id)
        if not existing:
            raise ReferenceNotFoundError(f"StudentProfile '{student_id}' does not exist")
        combined = list(existing.get("tags") or []) + list(new_tags)
        updated = self.update_profile_fields(student_id, {"tags": combined})
        return list(updated["tags"])

    def add_education_record(self, record: EducationRecord) -> EducationRecord:
        if not self.get_profile_by_id(record.student_id):
            raise ReferenceNotFoundError(f"StudentProfile '{record.student_id}' does not exist")
        self.education.insert_one(record.to_mongo())
        return record

    def get_education_records(self, student_id: str) -> list[dict[str, Any]]:
        return list(self.education.find({"student_id": student_id}))

    def add_document(self, document: StudentDocument) -> StudentDocument:
        if not self.get_profile_by_id(document.student_id):
            raise ReferenceNotFoundError(f"StudentProfile '{document.student_id}' does not exist")
        self.documents.insert_one(document.to_mongo())
        return document

    def get_documents(self, student_id: str) -> list[dict[str, Any]]:
        return list(self.documents.find({"student_id": student_id}))

    def apply_confirmed_voice_field(
        self,
        student_id: str,
        canonical_field: str,
        value: Any,
        confidence_score: float,
        session_id: str,
        user_confirmed: bool,
    ) -> dict[str, Any]:
        """Store a voice-extracted field only if confirmed or high-confidence + confirmed."""
        if not user_confirmed and confidence_score < 0.80:
            raise ValueError(
                "Low-confidence voice transcription cannot be written as confirmed profile data"
            )
        prov = FieldProvenance(
            source_type=SourceType.USER_VOICE,
            confidence_score=confidence_score,
            verification_status=(
                VerificationStatus.USER_CONFIRMED
                if user_confirmed
                else VerificationStatus.PENDING_CONFIRMATION
            ),
            user_confirmed=user_confirmed,
            session_id=session_id,
        )
        return self.update_profile_fields(
            student_id,
            {canonical_field: value},
            provenance={canonical_field: prov},
        )
