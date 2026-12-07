"""
Sahayak AI Engine — Document Vault & Intelligence Service.

Layer:
    Core → Services → Document

Responsibility:
    End-to-end business logic for citizen document management:
      - File magic-byte, MIME, and size validation
      - Document classification & SHA-256 deduplication / reuse
      - Secure private storage in MinIO (non-public keys, SHA-256, SSE flag)
      - Metadata & extracted field persistence in MongoDB (`citizen_documents`)
      - OCR extraction, field-level confidence scoring & cross-document checks
      - Citizen confirmation of uncertain fields & profile synchronization
      - Strict citizen ownership checks & safe deletion
      - DigiLocker document ingestion with explicit source separation
      - Reusable helper methods for downstream Sahayak AI agents
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.document.agent import DocumentIntelligenceAgent
from app.config import get_settings
from app.integrations.government.digilocker import DigiLockerAdapter
from app.integrations.minio.client import MinIOClient
from app.integrations.mongodb import MongoDBManager, get_mongo_manager
from app.observability.logging import get_logger
from app.schemas.common import AgentContext
from app.schemas.documents import (
    ConfirmedCitizenDetailsResponse,
    ConsistencyIssue,
    DocumentField,
    DocumentMetadata,
    DocumentResult,
    DocumentSource,
    DocumentStatus,
    DocumentStorageInfo,
    DocumentType,
)

logger = get_logger(__name__)

# Allowed upload MIME types -> canonical file extension
ALLOWED_UPLOAD_MIMES: dict[str, str] = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
}

_EXT_TO_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


class DocumentVaultError(Exception):
    """Base error for document vault operations."""

    def __init__(self, message: str, status_code: int = 400, code: str = "DOCUMENT_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class DocumentValidationError(DocumentVaultError):
    """Raised when uploaded file type, magic bytes, filename, or size is invalid."""

    def __init__(self, message: str, status_code: int = 400, code: str = "INVALID_DOCUMENT") -> None:
        super().__init__(message, status_code=status_code, code=code)


class DocumentNotFoundError(DocumentVaultError):
    """Raised when a requested document does not exist."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            f"Document '{document_id}' not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )


class DocumentAccessDeniedError(DocumentVaultError):
    """Raised when a citizen tries to access or delete another citizen's document."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            f"Access denied for document '{document_id}'.",
            status_code=403,
            code="DOCUMENT_ACCESS_DENIED",
        )


def _sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename.strip())
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned[:120] or "document.pdf"


def _detect_magic_mime(data: bytes) -> str | None:
    """Detect actual file format from magic bytes rather than trusting headers alone."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def _mask_aadhaar_value(value: Any) -> Any:
    """Never persist an unmasked 12-digit Aadhaar number."""
    if not isinstance(value, str):
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and re.fullmatch(r"[\d\s-]+", value.strip()):
        return f"XXXX-XXXX-{digits[-4:]}"
    return value


class DocumentService:
    """Service managing citizen document uploads, OCR extraction, MinIO storage, and vault queries."""

    def __init__(
        self,
        document_agent: DocumentIntelligenceAgent,
        minio_client: MinIOClient | None = None,
        mongo_manager: MongoDBManager | None = None,
        digilocker_adapter: DigiLockerAdapter | None = None,
    ) -> None:
        self._agent = document_agent
        self._minio = minio_client
        self._mongo = mongo_manager
        self._digilocker = digilocker_adapter

    def _get_mongo(self) -> MongoDBManager:
        if self._mongo is None:
            self._mongo = get_mongo_manager()
        return self._mongo

    def _get_minio(self) -> MinIOClient:
        if self._minio is None:
            settings = get_settings()
            self._minio = MinIOClient(
                endpoint=settings.storage.endpoint,
                access_key=settings.storage.access_key,
                secret_key=settings.storage.secret_key.get_secret_value(),
                bucket_name=settings.storage.bucket_name,
                secure=settings.storage.secure,
            )
        return self._minio

    def _get_digilocker(self) -> DigiLockerAdapter:
        if self._digilocker is None:
            self._digilocker = DigiLockerAdapter(mongo=self._get_mongo())
        return self._digilocker

    def validate_upload(
        self, filename: str, content_type: str, document_bytes: bytes
    ) -> tuple[str, str, str]:
        """Validate size, MIME allowlist, extension, and magic bytes.

        Returns (safe_filename, canonical_mime, extension).
        """
        settings = get_settings()
        max_bytes = settings.document_vault.max_upload_size_bytes

        if not document_bytes:
            raise DocumentValidationError("Uploaded file is empty.", status_code=400, code="EMPTY_FILE")

        if len(document_bytes) > max_bytes:
            raise DocumentValidationError(
                f"File size ({len(document_bytes)} bytes) exceeds maximum allowed limit ({max_bytes} bytes).",
                status_code=413,
                code="FILE_TOO_LARGE",
            )

        safe_name = _sanitize_filename(filename or "document.pdf")
        _, ext = os.path.splitext(safe_name.lower())
        declared_mime = (content_type or "").split(";")[0].strip().lower()

        if declared_mime in ("", "application/octet-stream") and ext in _EXT_TO_MIME:
            declared_mime = _EXT_TO_MIME[ext]

        if declared_mime not in ALLOWED_UPLOAD_MIMES:
            raise DocumentValidationError(
                f"Unsupported media type '{declared_mime}'. Allowed types: PDF, JPEG, PNG.",
                status_code=415,
                code="UNSUPPORTED_MEDIA_TYPE",
            )

        magic_mime = _detect_magic_mime(document_bytes)
        normalized_declared = "image/jpeg" if declared_mime == "image/jpg" else declared_mime
        if magic_mime is None or magic_mime != normalized_declared:
            raise DocumentValidationError(
                "File content signature (magic bytes) does not match declared PDF/JPEG/PNG type.",
                status_code=415,
                code="INVALID_FILE_SIGNATURE",
            )

        canonical_ext = ALLOWED_UPLOAD_MIMES[declared_mime]
        return safe_name, magic_mime, canonical_ext

    async def analyze_document(
        self, filename: str, content_type: str, document_bytes: bytes
    ) -> dict[str, Any]:
        """Stateless document analysis endpoint handler (backward compatible)."""
        safe_name, canonical_mime, _ = self.validate_upload(filename, content_type, document_bytes)
        context = AgentContext()
        result = await self._agent.execute(
            {
                "filename": safe_name,
                "content_type": canonical_mime,
                "document_bytes": document_bytes,
            },
            context,
        )
        output = dict(result.output_data)
        output.pop("raw_text", None)
        return output

    async def upload_document(
        self,
        citizen_id: str,
        filename: str,
        content_type: str,
        document_bytes: bytes,
        expected_type: DocumentType | None = None,
        run_ocr: bool = True,
        reuse_existing: bool = True,
    ) -> tuple[DocumentMetadata, bool]:
        """Validate, deduplicate/reuse, store in MinIO, extract via OCR, and persist metadata."""
        if not citizen_id:
            raise DocumentValidationError("Authenticated citizen_id is required.", status_code=401)

        safe_name, canonical_mime, ext = self.validate_upload(filename, content_type, document_bytes)
        sha256_hex = hashlib.sha256(document_bytes).hexdigest()
        mongo = self._get_mongo()

        # Check for duplicate upload reuse
        if reuse_existing:
            existing_raw = mongo.find_document_by_sha256(
                citizen_id=citizen_id,
                sha256=sha256_hex,
                doc_type=expected_type.value if expected_type else None,
            )
            if existing_raw:
                existing_meta = DocumentMetadata.model_validate(existing_raw)
                logger.info(
                    "document_reused",
                    citizen_id=citizen_id,
                    document_id=existing_meta.document_id,
                    doc_type=existing_meta.doc_type.value,
                )
                return existing_meta, True

        document_id = f"doc-{uuid.uuid4().hex[:12]}"
        existing_docs = mongo.list_citizen_documents(citizen_id)

        # Classify & extract if requested
        extracted_payload: dict[str, Any] = {}
        doc_type = expected_type or DocumentType.UNKNOWN
        if run_ocr:
            context = AgentContext(user_id=citizen_id)
            agent_res = await self._agent.execute(
                {
                    "document_id": document_id,
                    "filename": safe_name,
                    "content_type": canonical_mime,
                    "document_bytes": document_bytes,
                    "expected_type": expected_type.value if expected_type else None,
                    "existing_documents": existing_docs,
                },
                context,
            )
            extracted_payload = agent_res.output_data
            try:
                doc_type = DocumentType(extracted_payload.get("document_type", doc_type.value))
            except ValueError:
                doc_type = expected_type or DocumentType.OTHER

        # Store privately in MinIO
        minio = self._get_minio()
        settings = get_settings()
        object_key = minio.build_object_key(citizen_id, doc_type.value, ext)
        stored = await minio.put_object(
            object_name=object_key,
            data=document_bytes,
            content_type=canonical_mime,
            metadata={"citizen_id": citizen_id, "document_id": document_id, "doc_type": doc_type.value},
            sse_enabled=settings.document_vault.sse_enabled,
        )
        if not stored:
            raise DocumentVaultError(
                "Failed to store document securely in object storage.",
                status_code=503,
                code="STORAGE_UNAVAILABLE",
            )

        now = datetime.now(timezone.utc)
        delete_after = now + timedelta(days=settings.document_vault.raw_file_retention_days)
        storage_info = DocumentStorageInfo(
            bucket=minio.bucket_name,
            object_key=object_key,
            mime_type=canonical_mime,
            size_bytes=len(document_bytes),
            sha256=sha256_hex,
            encrypted=settings.document_vault.sse_enabled,
            delete_after=delete_after,
        )

        meta = self._build_metadata_from_extraction(
            document_id=document_id,
            citizen_id=citizen_id,
            doc_type=doc_type,
            source=DocumentSource.MANUAL_UPLOAD,
            original_filename=safe_name,
            storage=storage_info,
            extracted_payload=extracted_payload,
            is_authenticity_verified=False,
            now=now,
        )
        mongo.upsert_citizen_document(meta.model_dump(mode="json"))

        logger.info(
            "document_uploaded",
            citizen_id=citizen_id,
            document_id=document_id,
            doc_type=doc_type.value,
            status=meta.status.value,
            confidence=meta.overall_confidence,
        )
        return meta, False

    def _build_metadata_from_extraction(
        self,
        *,
        document_id: str,
        citizen_id: str,
        doc_type: DocumentType,
        source: DocumentSource,
        original_filename: str,
        storage: DocumentStorageInfo | None,
        extracted_payload: dict[str, Any],
        is_authenticity_verified: bool,
        now: datetime,
        existing_meta: DocumentMetadata | None = None,
    ) -> DocumentMetadata:
        fields_list = [
            DocumentField.model_validate(f) for f in extracted_payload.get("fields", [])
        ]
        fields_dict = {f.field_name: f for f in fields_list}
        consistency = [
            ConsistencyIssue.model_validate(c)
            for c in extracted_payload.get("consistency_issues", [])
        ]
        needs_confirmation = bool(extracted_payload.get("needs_user_confirmation", False))
        status = (
            DocumentStatus.NEEDS_CONFIRMATION
            if needs_confirmation
            else DocumentStatus.UPLOADED
        )
        issue_date = fields_dict["issue_date"].value if "issue_date" in fields_dict else None
        valid_until = fields_dict["expiry_date"].value if "expiry_date" in fields_dict else None

        return DocumentMetadata(
            document_id=document_id,
            citizen_id=citizen_id,
            doc_type=doc_type,
            source=source,
            status=status,
            original_filename=original_filename,
            storage=storage,
            classification_confidence=float(extracted_payload.get("classification_confidence", 0.0)),
            overall_confidence=float(extracted_payload.get("overall_confidence", 0.0)),
            extracted_fields=fields_dict,
            confirmed_fields=existing_meta.confirmed_fields if existing_meta else {},
            missing_fields=list(extracted_payload.get("missing_fields", [])),
            unclear_fields=list(extracted_payload.get("unclear_fields", [])),
            consistency_issues=consistency,
            warnings=list(extracted_payload.get("warnings", [])),
            quality_issues=list(extracted_payload.get("quality_issues", [])),
            needs_user_confirmation=needs_confirmation,
            is_authenticity_verified=is_authenticity_verified,
            issue_date=issue_date,
            valid_until=valid_until,
            created_at=existing_meta.created_at if existing_meta else now,
            updated_at=now,
            confirmed_at=existing_meta.confirmed_at if existing_meta else None,
        )

    def _get_owned_document_raw(self, document_id: str, citizen_id: str) -> dict[str, Any]:
        """Load document metadata and enforce strict citizen ownership."""
        raw = self._get_mongo().get_citizen_document(document_id)
        if not raw or raw.get("status") == DocumentStatus.DELETED.value:
            raise DocumentNotFoundError(document_id)
        if raw.get("citizen_id") != citizen_id:
            logger.warning(
                "document_ownership_violation",
                document_id=document_id,
                requester=citizen_id,
            )
            raise DocumentAccessDeniedError(document_id)
        return raw

    def get_document_metadata(self, document_id: str, citizen_id: str) -> DocumentMetadata:
        """Retrieve metadata for a single document owned by citizen_id."""
        raw = self._get_owned_document_raw(document_id, citizen_id)
        return DocumentMetadata.model_validate(raw)

    def list_documents(
        self,
        citizen_id: str,
        doc_type: DocumentType | None = None,
        status: DocumentStatus | None = None,
    ) -> list[DocumentMetadata]:
        """List all documents owned by citizen_id."""
        rows = self._get_mongo().list_citizen_documents(
            citizen_id=citizen_id,
            doc_type=doc_type.value if doc_type else None,
            status=status.value if status else None,
        )
        return [DocumentMetadata.model_validate(row) for row in rows]

    async def fetch_document_content(
        self, document_id: str, citizen_id: str
    ) -> tuple[DocumentMetadata, bytes]:
        """Fetch raw document bytes from MinIO after verifying ownership and SHA-256."""
        meta = self.get_document_metadata(document_id, citizen_id)
        if not meta.storage:
            raise DocumentVaultError(
                f"No stored file associated with document '{document_id}'.",
                status_code=404,
                code="FILE_NOT_IN_STORAGE",
            )

        data = await self._get_minio().get_object(meta.storage.object_key)
        if data is None:
            raise DocumentVaultError(
                f"Stored object for document '{document_id}' could not be retrieved.",
                status_code=404,
                code="STORAGE_OBJECT_MISSING",
            )

        actual_sha = hashlib.sha256(data).hexdigest()
        if meta.storage.sha256 and actual_sha != meta.storage.sha256:
            logger.error("document_integrity_mismatch", document_id=document_id)
            raise DocumentVaultError(
                "Stored document integrity check failed.",
                status_code=500,
                code="INTEGRITY_CHECK_FAILED",
            )
        return meta, data

    async def extract_document_data(
        self,
        document_id: str,
        citizen_id: str,
        expected_type: DocumentType | None = None,
    ) -> tuple[DocumentMetadata, DocumentResult]:
        """Run (or re-run) OCR extraction on a stored document."""
        meta, doc_bytes = await self.fetch_document_content(document_id, citizen_id)
        if meta.source == DocumentSource.DIGILOCKER and meta.extracted_fields:
            # Structured DigiLocker JSON/XML payloads already have verified fields;
            # binary DigiLocker PDFs with empty extracted_fields fall through to OCR
            # while preserving meta.is_authenticity_verified.
            fields = list(meta.extracted_fields.values())
            result = DocumentResult(
                document_id=meta.document_id,
                document_type=meta.doc_type,
                classification_confidence=meta.classification_confidence,
                fields=fields,
                overall_confidence=meta.overall_confidence,
                warnings=meta.warnings,
                quality_issues=meta.quality_issues,
                missing_fields=meta.missing_fields,
                unclear_fields=meta.unclear_fields,
                consistency_issues=meta.consistency_issues,
                is_valid=True,
                needs_user_confirmation=meta.needs_user_confirmation,
            )
            return meta, result

        mongo = self._get_mongo()
        existing_docs = mongo.list_citizen_documents(citizen_id)
        mime_type = meta.storage.mime_type if meta.storage else "application/pdf"

        context = AgentContext(user_id=citizen_id)
        agent_res = await self._agent.execute(
            {
                "document_id": document_id,
                "filename": meta.original_filename,
                "content_type": mime_type,
                "document_bytes": doc_bytes,
                "expected_type": (expected_type or meta.doc_type).value,
                "existing_documents": existing_docs,
            },
            context,
        )
        extracted_payload = agent_res.output_data
        try:
            resolved_type = DocumentType(extracted_payload.get("document_type", meta.doc_type.value))
        except ValueError:
            resolved_type = meta.doc_type

        now = datetime.now(timezone.utc)
        updated_meta = self._build_metadata_from_extraction(
            document_id=document_id,
            citizen_id=citizen_id,
            doc_type=resolved_type,
            source=meta.source,
            original_filename=meta.original_filename,
            storage=meta.storage,
            extracted_payload=extracted_payload,
            is_authenticity_verified=meta.is_authenticity_verified,
            now=now,
            existing_meta=meta,
        )
        mongo.upsert_citizen_document(updated_meta.model_dump(mode="json"))

        result = DocumentResult(
            document_id=document_id,
            document_type=updated_meta.doc_type,
            classification_confidence=updated_meta.classification_confidence,
            fields=list(updated_meta.extracted_fields.values()),
            overall_confidence=updated_meta.overall_confidence,
            warnings=updated_meta.warnings,
            quality_issues=updated_meta.quality_issues,
            missing_fields=updated_meta.missing_fields,
            unclear_fields=updated_meta.unclear_fields,
            consistency_issues=updated_meta.consistency_issues,
            is_valid=bool(extracted_payload.get("is_valid", True)),
            needs_user_confirmation=updated_meta.needs_user_confirmation,
        )
        return updated_meta, result

    def confirm_document_data(
        self,
        document_id: str,
        citizen_id: str,
        confirmed_fields: dict[str, Any],
        accept_extracted_defaults: bool = True,
        doc_type: DocumentType | None = None,
    ) -> DocumentMetadata:
        """Persist citizen-confirmed values for uncertain/missing OCR fields."""
        meta = self.get_document_metadata(document_id, citizen_id)
        if doc_type is not None:
            meta.doc_type = doc_type

        merged: dict[str, Any] = {}
        if accept_extracted_defaults:
            for fname, field_obj in meta.extracted_fields.items():
                merged[fname] = _mask_aadhaar_value(field_obj.value)

        for fname, val in confirmed_fields.items():
            if val is not None and str(val).strip() != "":
                cleaned = _mask_aadhaar_value(val) if meta.doc_type == DocumentType.AADHAAR else val
                merged[fname] = cleaned

        for fname, val in merged.items():
            if fname in meta.extracted_fields:
                meta.extracted_fields[fname].confirmed = True
                meta.extracted_fields[fname].confirmed_value = str(val)
                meta.extracted_fields[fname].needs_review = False
            else:
                meta.extracted_fields[fname] = DocumentField(
                    field_name=fname,
                    value=str(val),
                    confidence=1.0,
                    needs_review=False,
                    confirmed=True,
                    confirmed_value=str(val),
                    source="citizen_confirmed",
                )

        meta.confirmed_fields = merged
        meta.missing_fields = [f for f in meta.missing_fields if f not in merged]
        meta.unclear_fields = []
        meta.needs_user_confirmation = False
        meta.status = (
            DocumentStatus.VERIFIED
            if meta.is_authenticity_verified
            else DocumentStatus.CONFIRMED
        )
        if "issue_date" in merged:
            meta.issue_date = str(merged["issue_date"])
        if "expiry_date" in merged:
            meta.valid_until = str(merged["expiry_date"])

        now = datetime.now(timezone.utc)
        meta.confirmed_at = now
        meta.updated_at = now

        # Re-run cross-document consistency check with confirmed values
        mongo = self._get_mongo()
        existing_docs = mongo.list_citizen_documents(citizen_id)
        validator = self._agent._pipeline._validator
        meta.consistency_issues = validator.check_cross_document_consistency(
            current_document_id=meta.document_id,
            current_doc_type=meta.doc_type,
            current_fields=merged,
            existing_documents=existing_docs,
        )

        mongo.upsert_citizen_document(meta.model_dump(mode="json"))
        mongo.sync_confirmed_document_to_profile(
            citizen_id,
            {
                "doc_id": meta.document_id,
                "doc_type": meta.doc_type.value,
                "source": meta.source.value,
                "verified": meta.is_authenticity_verified,
                "confirmed": True,
                "extracted_info": merged,
            },
        )
        logger.info(
            "document_confirmed",
            citizen_id=citizen_id,
            document_id=document_id,
            fields_count=len(merged),
        )
        return meta

    async def delete_document(
        self, document_id: str, citizen_id: str
    ) -> tuple[bool, bool]:
        """Verify ownership, delete object from MinIO, and remove metadata from MongoDB."""
        meta = self.get_document_metadata(document_id, citizen_id)

        storage_deleted = True
        if meta.storage and meta.storage.object_key:
            storage_deleted = await self._get_minio().delete_object(meta.storage.object_key)

        db_deleted = self._get_mongo().delete_citizen_document(document_id, citizen_id)
        if db_deleted:
            self._get_mongo().remove_document_from_profile(citizen_id, document_id)
        logger.info(
            "document_deleted",
            citizen_id=citizen_id,
            document_id=document_id,
            storage_deleted=storage_deleted,
            db_deleted=db_deleted,
        )
        return db_deleted, storage_deleted

    async def ingest_digilocker_document(
        self,
        request_id: str,
        citizen_id: str,
        doc_type: DocumentType = DocumentType.AADHAAR,
        doc_uri: str | None = None,
    ) -> tuple[DocumentMetadata, str]:
        """Fetch a consented document from DigiLocker adapter and store it in the vault."""
        adapter = self._get_digilocker()
        try:
            payload = await adapter.fetch_document_payload(
                request_id=request_id,
                citizen_id=citizen_id,
                doc_type=doc_type,
                doc_uri=doc_uri,
            )
        except PermissionError as exc:
            raise DocumentAccessDeniedError(request_id) from exc

        content_bytes: bytes = payload["content_bytes"]
        mode: str = payload["mode"]
        is_verified: bool = bool(payload["is_authenticity_verified"])
        fields: dict[str, str] = payload.get("fields", {})
        filename: str = payload.get("filename", f"digilocker_{doc_type.value}.json")
        mime_type: str = payload.get("mime_type", "application/json")
        ext = "pdf" if "pdf" in mime_type else "json"

        document_id = f"dl-{uuid.uuid4().hex[:12]}"
        minio = self._get_minio()
        settings = get_settings()
        object_key = minio.build_object_key(citizen_id, f"digilocker_{doc_type.value}", ext)
        await minio.put_object(
            object_name=object_key,
            data=content_bytes,
            content_type=mime_type,
            metadata={"citizen_id": citizen_id, "document_id": document_id, "source": "digilocker"},
            sse_enabled=settings.document_vault.sse_enabled,
        )

        now = datetime.now(timezone.utc)
        storage_info = DocumentStorageInfo(
            bucket=minio.bucket_name,
            object_key=object_key,
            mime_type=mime_type,
            size_bytes=len(content_bytes),
            sha256=hashlib.sha256(content_bytes).hexdigest(),
            encrypted=settings.document_vault.sse_enabled,
            delete_after=now + timedelta(days=settings.document_vault.raw_file_retention_days),
        )

        doc_fields: dict[str, DocumentField] = {}
        confirmed_map: dict[str, Any] = {}
        for k, v in fields.items():
            safe_val = _mask_aadhaar_value(v) if doc_type == DocumentType.AADHAAR else v
            doc_fields[k] = DocumentField(
                field_name=k,
                value=str(safe_val),
                confidence=1.0 if is_verified else 0.9,
                needs_review=not is_verified,
                confirmed=is_verified,
                confirmed_value=str(safe_val) if is_verified else None,
                source=f"digilocker_{mode}",
            )
            if is_verified:
                confirmed_map[k] = safe_val

        meta = DocumentMetadata(
            document_id=document_id,
            citizen_id=citizen_id,
            doc_type=doc_type,
            source=DocumentSource.DIGILOCKER,
            status=DocumentStatus.VERIFIED if is_verified else DocumentStatus.NEEDS_CONFIRMATION,
            original_filename=filename,
            storage=storage_info,
            classification_confidence=1.0,
            overall_confidence=1.0 if is_verified else 0.9,
            extracted_fields=doc_fields,
            confirmed_fields=confirmed_map,
            needs_user_confirmation=not is_verified,
            is_authenticity_verified=is_verified,
            issue_date=fields.get("issue_date"),
            valid_until=fields.get("expiry_date"),
            digilocker_request_id=request_id,
            digilocker_uri=payload.get("digilocker_uri"),
            warnings=[payload["notice"]] if payload.get("notice") else [],
            created_at=now,
            updated_at=now,
            confirmed_at=now if is_verified else None,
        )
        self._get_mongo().upsert_citizen_document(meta.model_dump(mode="json"))
        if is_verified and confirmed_map:
            self._get_mongo().sync_confirmed_document_to_profile(
                citizen_id,
                {
                    "doc_id": meta.document_id,
                    "doc_type": meta.doc_type.value,
                    "source": meta.source.value,
                    "verified": True,
                    "confirmed": True,
                    "extracted_info": confirmed_map,
                },
            )
        return meta, mode

    def verify_document_status(self, document_id: str, citizen_id: str) -> dict[str, Any]:
        """Return clear provenance and verification status without treating OCR as government proof."""
        meta = self.get_document_metadata(document_id, citizen_id)
        return {
            "document_id": meta.document_id,
            "doc_type": meta.doc_type.value,
            "source": meta.source.value,
            "status": meta.status.value,
            "is_authenticity_verified": meta.is_authenticity_verified,
            "needs_user_confirmation": meta.needs_user_confirmation,
            "overall_confidence": meta.overall_confidence,
            "consistency_issues": [c.model_dump() for c in meta.consistency_issues],
            "authenticity_note": (
                "Cryptographically/issuer-verified via live DigiLocker."
                if meta.is_authenticity_verified
                else "Not issuer-verified; manual OCR or mock DigiLocker data requires human/portal verification."
            ),
        }

    def get_confirmed_citizen_details(self, citizen_id: str) -> ConfirmedCitizenDetailsResponse:
        """Aggregate confirmed (and DigiLocker verified) citizen facts for Sahayak AI agents."""
        docs = self.list_documents(citizen_id)
        confirmed_docs = [
            d for d in docs
            if d.status in (DocumentStatus.CONFIRMED, DocumentStatus.VERIFIED) or bool(d.confirmed_fields)
        ]

        facts: dict[str, Any] = {}
        documents_by_type: dict[str, dict[str, Any]] = {}
        sources: dict[str, str] = {}
        all_issues: list[ConsistencyIssue] = []

        # Process oldest -> newest so latest confirmed docs win, while verified DigiLocker takes priority
        ordered = sorted(
            confirmed_docs,
            key=lambda d: (1 if d.is_authenticity_verified else 0, d.updated_at.isoformat()),
        )
        for doc in ordered:
            doc_facts = dict(doc.confirmed_fields)
            documents_by_type[doc.doc_type.value] = {
                "document_id": doc.document_id,
                "source": doc.source.value,
                "status": doc.status.value,
                "is_authenticity_verified": doc.is_authenticity_verified,
                "fields": doc_facts,
                "valid_until": doc.valid_until,
            }
            for k, v in doc_facts.items():
                if v not in (None, ""):
                    facts[k] = v
                    sources[k] = f"{doc.source.value}:{doc.doc_type.value}:{doc.document_id}"
            all_issues.extend(doc.consistency_issues)

        return ConfirmedCitizenDetailsResponse(
            citizen_id=citizen_id,
            documents_count=len(docs),
            confirmed_documents_count=len(confirmed_docs),
            facts=facts,
            documents_by_type=documents_by_type,
            consistency_issues=all_issues,
            sources=sources,
        )
