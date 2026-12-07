"""Repository for independent scholarship applications and immutable snapshots."""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.db.connection import MongoDatabaseConnection
from app.db.models.application import (
    Application,
    ApplicationFieldValue,
    ApplicationStatusHistory,
    WorkflowStep,
)
from app.db.models.base import SourceType, utc_now
from app.db.repositories.student_repo import ReferenceNotFoundError


class ApplicationRepository:
    """Manages student applications, profile snapshots, and status history."""

    def __init__(self, conn: MongoDatabaseConnection) -> None:
        self.conn = conn
        self.applications = conn.collection("applications")
        self.history = conn.collection("application_status_history")
        self.profiles = conn.collection("student_profiles")
        self.education = conn.collection("education_records")
        self.schemes = conn.collection("scholarship_schemes")
        self.versions = conn.collection("scheme_versions")

    def create_application(
        self,
        application_code: str,
        student_id: str,
        scheme_id: str,
        scheme_version_id: str,
        academic_year: str,
        attached_document_ids: list[str] | None = None,
        submit_now: bool = False,
    ) -> Application:
        profile = self.profiles.find_one({"_id": ObjectId(student_id)})
        if not profile:
            raise ReferenceNotFoundError(f"StudentProfile '{student_id}' does not exist")
        if not self.schemes.find_one({"_id": ObjectId(scheme_id)}):
            raise ReferenceNotFoundError(f"ScholarshipScheme '{scheme_id}' does not exist")
        version = self.versions.find_one({"_id": ObjectId(scheme_version_id)})
        if not version:
            raise ReferenceNotFoundError(f"SchemeVersion '{scheme_version_id}' does not exist")

        edu_records = list(self.education.find({"student_id": student_id, "is_current": True}))
        snapshot = {
            "full_name": profile.get("full_name"),
            "date_of_birth": str(profile.get("date_of_birth")),
            "gender": profile.get("gender"),
            "state": profile.get("state"),
            "district": profile.get("district"),
            "domicile_state": profile.get("domicile_state"),
            "category": profile.get("category"),
            "annual_family_income": profile.get("annual_family_income"),
            "disability_percentage": profile.get("disability_percentage"),
            "bank_account_aadhaar_seeded": profile.get("bank_account_aadhaar_seeded"),
            "current_education": edu_records[0] if edu_records else None,
        }

        field_values = [
            ApplicationFieldValue(
                canonical_field=k,
                value=v,
                source_type=SourceType.USER_MANUAL,
                confidence_score=1.0,
                user_confirmed=True,
            )
            for k, v in snapshot.items()
            if v is not None and k != "current_education"
        ]

        stages = version.get("verification_stages") or ["SUBMITTED"]
        workflow_steps = [
            WorkflowStep(step_name=stage, status="completed" if idx == 0 and submit_now else "pending")
            for idx, stage in enumerate(stages)
        ]

        initial_status = "SUBMITTED" if submit_now else "DRAFT"
        app = Application(
            application_code=application_code,
            user_id=profile["user_id"],
            student_id=student_id,
            scheme_id=scheme_id,
            scheme_version_id=scheme_version_id,
            academic_year=academic_year,
            status=initial_status,
            submitted_profile_snapshot=snapshot if submit_now else {},
            field_values=field_values,
            workflow_steps=workflow_steps,
            attached_document_ids=attached_document_ids or [],
            submitted_at=utc_now() if submit_now else None,
        )
        self.applications.insert_one(app.to_mongo())
        self.history.insert_one(
            ApplicationStatusHistory(
                application_id=app.id,
                previous_status=None,
                new_status=initial_status,
                stage_actor="student",
                remarks="Application created",
            ).to_mongo()
        )
        return app

    def transition_status(
        self,
        application_id: str,
        new_status: str,
        stage_actor: str,
        remarks: str | None = None,
    ) -> dict[str, Any]:
        app = self.applications.find_one({"_id": ObjectId(application_id)})
        if not app:
            raise ReferenceNotFoundError(f"Application '{application_id}' does not exist")
        prev_status = app["status"]
        update_fields: dict[str, Any] = {"status": new_status, "updated_at": utc_now()}
        if new_status == "SUBMITTED" and not app.get("submitted_profile_snapshot"):
            profile = self.profiles.find_one({"_id": ObjectId(app["student_id"])}) or {}
            update_fields["submitted_profile_snapshot"] = {
                "full_name": profile.get("full_name"),
                "annual_family_income": profile.get("annual_family_income"),
                "category": profile.get("category"),
                "state": profile.get("state"),
            }
            update_fields["submitted_at"] = utc_now()

        self.applications.update_one({"_id": ObjectId(application_id)}, {"$set": update_fields})
        self.history.insert_one(
            ApplicationStatusHistory(
                application_id=application_id,
                previous_status=prev_status,
                new_status=new_status,
                stage_actor=stage_actor,
                remarks=remarks,
            ).to_mongo()
        )
        return self.applications.find_one({"_id": ObjectId(application_id)})

    def get_applications_by_student(self, student_id: str) -> list[dict[str, Any]]:
        return list(self.applications.find({"student_id": student_id}))

    def get_status_history(self, application_id: str) -> list[dict[str, Any]]:
        return list(self.history.find({"application_id": application_id}).sort("changed_at", 1))
