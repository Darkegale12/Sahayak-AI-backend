"""
Citizen AI Engine — Document Schemas.

Layer:
    Core → Schemas → Documents

Responsibility:
    Data contracts for the document intelligence pipeline including
    classification, OCR, entity extraction, and validation.
    OCR confidence must always be reported — the system never
    blindly trusts OCR output.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DocumentType(StrEnum):
    """Recognized Indian identity and supporting document types."""

    AADHAAR = "aadhaar"
    PAN = "pan"
    VOTER_ID = "voter_id"
    DRIVING_LICENSE = "driving_license"
    PASSPORT = "passport"
    INCOME_CERTIFICATE = "income_certificate"
    CASTE_CERTIFICATE = "caste_certificate"
    DOMICILE_CERTIFICATE = "domicile_certificate"
    RATION_CARD = "ration_card"
    BANK_STATEMENT = "bank_statement"
    ELECTRICITY_BILL = "electricity_bill"
    BIRTH_CERTIFICATE = "birth_certificate"
    DISABILITY_CERTIFICATE = "disability_certificate"
    OTHER = "other"
    UNKNOWN = "unknown"


class DocumentField(BaseModel):
    """A single extracted field from a document."""

    field_name: str
    value: str
    confidence: float = Field(ge=0.0, le=1.0)
    bounding_box: list[float] | None = Field(
        default=None, description="[x1, y1, x2, y2] normalized coordinates"
    )
    needs_review: bool = Field(default=False)


class DocumentResult(BaseModel):
    """Structured output from document processing."""

    document_id: str
    document_type: DocumentType
    classification_confidence: float = Field(ge=0.0, le=1.0)
    fields: list[DocumentField] = Field(default_factory=list)
    raw_text: str | None = Field(
        default=None, description="Full extracted text (redacted in logs)"
    )
    overall_confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    quality_issues: list[str] = Field(
        default_factory=list,
        description="Detected quality problems (blur, low resolution, etc.)",
    )
    is_valid: bool = Field(default=True)
    needs_user_confirmation: bool = Field(default=False)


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
