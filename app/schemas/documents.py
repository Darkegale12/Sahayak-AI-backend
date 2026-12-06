"""
Sahayak AI Engine — Document Vault & Intelligence Schemas.

Layer:
    Core → Schemas → Documents

Responsibility:
    Data contracts for document management, secure object storage metadata,
    classification, OCR extraction, confidence scoring, cross-document
    consistency checks, citizen confirmation, and DigiLocker source tracking.
    OCR extraction is never treated as proof of document authenticity.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class DocumentType(StrEnum):
    """Recognized Indian identity and supporting welfare document types."""

    # Core required categories
    AADHAAR = "aadhaar"
    INCOME_CERTIFICATE = "income_certificate"
    CASTE_CERTIFICATE = "caste_certificate"
    DOMICILE_CERTIFICATE = "domicile_certificate"
    RATION_CARD = "ration_card"
    LAND_RECORD = "land_record"
    BANK_PASSBOOK = "bank_passbook"
    DISABILITY_CERTIFICATE = "disability_certificate"
    EDUCATION_CERTIFICATE = "education_certificate"

    # Additional compatible document types
    PAN = "pan"
    VOTER_ID = "voter_id"
    DRIVING_LICENSE = "driving_license"
    PASSPORT = "passport"
    BANK_STATEMENT = "bank_statement"
    ELECTRICITY_BILL = "electricity_bill"
    BIRTH_CERTIFICATE = "birth_certificate"
    OTHER = "other"
    UNKNOWN = "unknown"


class DocumentSource(StrEnum):
    """Origin of a document record so manual uploads and DigiLocker stay distinct."""

    MANUAL_UPLOAD = "upload"
    DIGILOCKER = "digilocker"


class DocumentStatus(StrEnum):
    """Lifecycle status of a document in the citizen vault."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    NEEDS_CONFIRMATION = "needs_confirmation"
    CONFIRMED = "confirmed"
    VERIFIED = "verified"
    REJECTED = "rejected"
    DELETED = "deleted"


class DocumentStorageInfo(BaseModel):
    """Pointer to an object in MinIO/S3 without exposing raw URLs or credentials."""

    bucket: str
    object_key: str
    mime_type: str
    size_bytes: int = Field(ge=0)
    sha256: str
    encrypted: bool = True
    delete_after: datetime | None = None


class DocumentField(BaseModel):
    """A single extracted field from a document with confidence and review status."""

    field_name: str
    value: str
    confidence: float = Field(ge=0.0, le=1.0)
    bounding_box: list[float] | None = Field(
        default=None, description="[x1, y1, x2, y2] normalized coordinates"
    )
    needs_review: bool = Field(default=False)
    confirmed: bool = Field(default=False)
    confirmed_value: str | None = Field(default=None)
    source: str = Field(default="ocr")


class ConsistencyIssue(BaseModel):
    """Detected cross-document mismatch requiring citizen review."""

    field_name: str
    severity: Literal["warning", "conflict"] = "warning"
    current_document_id: str
    conflicting_document_id: str
    current_value: str
    other_value: str
    message: str


class DocumentResult(BaseModel):
    """Structured output from document OCR & classification processing."""

    document_id: str
    document_type: DocumentType
    classification_confidence: float = Field(ge=0.0, le=1.0)
    fields: list[DocumentField] = Field(default_factory=list)
    raw_text: str | None = Field(
        default=None, description="Extracted text (redacted in logs; optional in API)"
    )
    overall_confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    quality_issues: list[str] = Field(
        default_factory=list,
        description="Detected quality problems (blur, low resolution, etc.)",
    )
    missing_fields: list[str] = Field(default_factory=list)
    unclear_fields: list[str] = Field(default_factory=list)
    consistency_issues: list[ConsistencyIssue] = Field(default_factory=list)
    is_valid: bool = Field(default=True)
    needs_user_confirmation: bool = Field(default=False)
    authenticity_disclaimer: str = Field(
        default=(
            "OCR extraction only reads text from an uploaded file and does NOT "
            "cryptographically verify document authenticity."
        )
    )


class DocumentMetadata(BaseModel):
    """Persistent citizen document metadata stored in MongoDB `citizen_documents`."""

    document_id: str
    citizen_id: str
    schema_version: int = 1
    doc_type: DocumentType
    source: DocumentSource = DocumentSource.MANUAL_UPLOAD
    status: DocumentStatus = DocumentStatus.UPLOADED
    original_filename: str
    storage: DocumentStorageInfo | None = None
    classification_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    overall_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    extracted_fields: dict[str, DocumentField] = Field(default_factory=dict)
    confirmed_fields: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    unclear_fields: list[str] = Field(default_factory=list)
    consistency_issues: list[ConsistencyIssue] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    quality_issues: list[str] = Field(default_factory=list)
    needs_user_confirmation: bool = Field(default=False)
    is_authenticity_verified: bool = Field(
        default=False,
        description="False for manual OCR uploads; True only for verified issuer pulls (e.g. live DigiLocker).",
    )
    issue_date: str | None = None
    valid_until: str | None = None
    digilocker_request_id: str | None = None
    digilocker_uri: str | None = None
    reused_from_document_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    confirmed_at: datetime | None = None


class DocumentAnalysisRequest(BaseModel):
    """Request to analyze an uploaded document."""

    document_id: str = Field(description="Reference to uploaded file in MinIO")
    filename: str
    content_type: str = Field(description="MIME type (image/jpeg, application/pdf, etc.)")
    expected_type: DocumentType | None = Field(
        default=None, description="Hint for expected document type"
    )
    extract_fields: list[str] | None = Field(
        default=None, description="Specific fields to extract"
    )


class DocumentAnalysisResponse(BaseModel):
    """Response from document analysis."""

    result: DocumentResult
    processing_time_ms: float | None = None


class DocumentUploadResponse(BaseModel):
    """Response returned after uploading (or reusing) a document in the vault."""

    document: DocumentMetadata
    reused: bool = False
    message: str


class DocumentListResponse(BaseModel):
    """List of documents belonging to an authenticated citizen."""

    citizen_id: str
    total: int
    documents: list[DocumentMetadata]


class DocumentExtractResponse(BaseModel):
    """Result of running OCR extraction and cross-document checks on a vault document."""

    document: DocumentMetadata
    extraction: DocumentResult


class DocumentConfirmRequest(BaseModel):
    """Citizen confirmation or correction of uncertain extracted document fields."""

    confirmed_fields: dict[str, Any] = Field(
        default_factory=dict,
        description="Map of field_name -> citizen-confirmed value",
    )
    accept_extracted_defaults: bool = Field(
        default=True,
        description="Whether to accept unedited extracted fields alongside overrides",
    )
    doc_type: DocumentType | None = Field(
        default=None,
        description="Optional corrected document category",
    )


class DocumentConfirmResponse(BaseModel):
    """Response after citizen confirms extracted information."""

    document: DocumentMetadata
    confirmed_fields: dict[str, Any]
    consistency_issues: list[ConsistencyIssue] = Field(default_factory=list)
    message: str


class DocumentDeleteResponse(BaseModel):
    """Confirmation of authorized document deletion."""

    document_id: str
    deleted: bool
    storage_deleted: bool
    message: str


class ConfirmedCitizenDetailsResponse(BaseModel):
    """Aggregated confirmed facts across a citizen's vault for downstream agents."""

    citizen_id: str
    documents_count: int
    confirmed_documents_count: int
    facts: dict[str, Any] = Field(default_factory=dict)
    documents_by_type: dict[str, dict[str, Any]] = Field(default_factory=dict)
    consistency_issues: list[ConsistencyIssue] = Field(default_factory=list)
    sources: dict[str, str] = Field(default_factory=dict)


class DigiLockerStartRequest(BaseModel):
    """Request to initiate a DigiLocker consent session."""

    redirect_url: str | None = None
    scopes: list[DocumentType] = Field(
        default_factory=lambda: [DocumentType.AADHAAR],
        description="Requested document categories",
    )
    purpose: str = Field(default="scheme_eligibility_and_application")


class DigiLockerStartResponse(BaseModel):
    """Response from initiating a DigiLocker consent session."""

    success: bool
    mode: Literal["live_setu", "mock"]
    request_id: str
    status: str
    consent_url: str | None = None
    valid_upto: str | None = None
    notice: str | None = None


class DigiLockerStatusResponse(BaseModel):
    """Consent status for a citizen's DigiLocker session."""

    request_id: str
    citizen_id: str
    mode: Literal["live_setu", "mock"]
    status: str
    scopes: list[str] = Field(default_factory=list)
    consent_granted_at: str | None = None
    notice: str | None = None


class DigiLockerFetchRequest(BaseModel):
    """Request to fetch a consented document from DigiLocker into the vault."""

    doc_type: DocumentType = DocumentType.AADHAAR
    doc_uri: str | None = None


class DigiLockerFetchResponse(BaseModel):
    """Result of fetching a DigiLocker document into the citizen vault."""

    mode: Literal["live_setu", "mock"]
    source: DocumentSource = DocumentSource.DIGILOCKER
    is_authenticity_verified: bool
    document: DocumentMetadata
    message: str
