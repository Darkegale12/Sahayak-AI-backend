"""Repository for scholarship sources, schemes, versions, and canonical field mappings."""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.db.connection import MongoDatabaseConnection
from app.db.models.scholarship import (
    FieldDefinition,
    ScholarshipScheme,
    ScholarshipSource,
    SchemeFieldRequirement,
    SchemeVersion,
)
from app.db.repositories.student_repo import ReferenceNotFoundError


class ScholarshipRepository:
    """Manages versioned scholarship rules and canonical field mappings."""

    def __init__(self, conn: MongoDatabaseConnection) -> None:
        self.conn = conn
        self.sources = conn.collection("scholarship_sources")
        self.schemes = conn.collection("scholarship_schemes")
        self.versions = conn.collection("scheme_versions")
        self.fields = conn.collection("field_definitions")
        self.requirements = conn.collection("scheme_field_requirements")

    def upsert_source(self, source: ScholarshipSource) -> dict[str, Any]:
        existing = self.sources.find_one({"source_code": source.source_code})
        if existing:
            return existing
        self.sources.insert_one(source.to_mongo())
        return source.to_mongo()

    def create_scheme(self, scheme: ScholarshipScheme) -> ScholarshipScheme:
        for ref_id, label in (
            (scheme.owner_source_id, "owner_source_id"),
            (scheme.info_source_id, "info_source_id"),
            (scheme.application_portal_id, "application_portal_id"),
        ):
            if not self.sources.find_one({"_id": ObjectId(ref_id)}):
                raise ReferenceNotFoundError(f"Referenced {label} '{ref_id}' does not exist")
        self.schemes.insert_one(scheme.to_mongo())
        return scheme

    def get_scheme_by_code(self, scheme_code: str) -> dict[str, Any] | None:
        return self.schemes.find_one({"scheme_code": scheme_code})

    def create_scheme_version(self, version: SchemeVersion) -> SchemeVersion:
        if not self.schemes.find_one({"_id": ObjectId(version.scheme_id)}):
            raise ReferenceNotFoundError(f"Scheme '{version.scheme_id}' does not exist")
        self.versions.insert_one(version.to_mongo())
        return version

    def get_latest_scheme_version(self, scheme_id: str) -> dict[str, Any] | None:
        docs = list(self.versions.find({"scheme_id": scheme_id}).sort("academic_year", -1).limit(1))
        return docs[0] if docs else None

    def create_field_definition(self, field_def: FieldDefinition) -> FieldDefinition:
        self.fields.insert_one(field_def.to_mongo())
        return field_def

    def get_field_by_name(self, canonical_name: str) -> dict[str, Any] | None:
        return self.fields.find_one({"canonical_name": canonical_name})

    def add_field_requirement(self, req: SchemeFieldRequirement) -> SchemeFieldRequirement:
        if not self.versions.find_one({"_id": ObjectId(req.scheme_version_id)}):
            raise ReferenceNotFoundError(f"SchemeVersion '{req.scheme_version_id}' does not exist")
        if not self.fields.find_one({"_id": ObjectId(req.field_definition_id)}):
            raise ReferenceNotFoundError(
                f"FieldDefinition '{req.field_definition_id}' does not exist"
            )
        self.requirements.insert_one(req.to_mongo())
        return req

    def get_requirements_for_version(self, scheme_version_id: str) -> list[dict[str, Any]]:
        return list(self.requirements.find({"scheme_version_id": scheme_version_id}))
