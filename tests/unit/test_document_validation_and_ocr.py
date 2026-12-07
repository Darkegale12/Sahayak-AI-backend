"""Unit tests for document validation, OCR extraction, confidence scoring, storage, and PII redaction."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
from PIL import Image

fitz = pytest.importorskip("fitz")

from app.agents.document.agent import DocumentIntelligenceAgent
from app.integrations.minio.client import MinIOClient
from app.integrations.mongodb import MongoDBManager
from app.observability.logging import redact_message, redact_value
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.pipeline import DocumentProcessingPipeline
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator
from app.providers.base import OCRProvider
from app.providers.ocr import PaddleOCRProvider
from app.schemas.documents import DocumentStatus, DocumentType
from app.services.document_service import (
    DocumentAccessDeniedError,
    DocumentService,
    DocumentValidationError,
)


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_png_bytes(width: int = 800, height: int = 600) -> bytes:
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(width: int = 800, height: int = 600) -> bytes:
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class StubOCRProvider(OCRProvider):
    """Deterministic OCR provider stub for testing low/mixed confidence and field extraction."""

    def __init__(self, text: str, confidence: float, regions: list[dict[str, Any]] | None = None) -> None:
        self._text = text
        self._confidence = confidence
        self._regions = regions or []

    async def extract_text(self, image_bytes: bytes, *, language: str = "en") -> dict[str, Any]:
        return {"text": self._text, "confidence": self._confidence, "regions": self._regions}

    async def extract_from_pdf(
        self, pdf_bytes: bytes, *, language: str = "en", pages: list[int] | None = None
    ) -> dict[str, Any]:
        return {
            "pages": [{"page_number": 1, "text": self._text, "confidence": self._confidence}],
            "full_text": self._text,
            "confidence": self._confidence,
            "regions": self._regions,
        }


def _build_service(ocr_provider: OCRProvider | None = None) -> DocumentService:
    provider = ocr_provider or PaddleOCRProvider(enable_paddle=False)
    preprocessor = DocumentPreprocessor()
    extractor = OCRExtractor(provider)
    validator = OCRValidator(min_confidence_threshold=0.75)
    pipeline = DocumentProcessingPipeline(preprocessor, extractor, validator)
    agent = DocumentIntelligenceAgent(pipeline)
    minio = MinIOClient(use_in_memory_fallback=True)
    mongo = MongoDBManager(uri="mongodb://127.0.0.1:29999", db_name="test_sahayak_vault")
    return DocumentService(document_agent=agent, minio_client=minio, mongo_manager=mongo)


@pytest.mark.asyncio
async def test_valid_pdf_upload_extracts_income_certificate_and_stores_in_minio():
    service = _build_service()
    pdf_bytes = _make_pdf_bytes(
        "INCOME CERTIFICATE\n"
        "Certificate No: INC-UP-2026-4412\n"
        "Full Name: Ramesh Kumar\n"
        "Annual Income: Rs. 150000\n"
        "Issue Date: 01/03/2026\n"
        "Valid Upto: 31/03/2027\n"
        "Issuing Authority: Tehsildar Varanasi\n"
    )

    meta, reused = await service.upload_document(
        citizen_id="cit-1",
        filename="income_cert.pdf",
        content_type="application/pdf",
        document_bytes=pdf_bytes,
    )

    assert reused is False
    assert meta.doc_type == DocumentType.INCOME_CERTIFICATE
    assert meta.is_authenticity_verified is False
    assert meta.storage is not None
    assert meta.storage.bucket == "sahayak-docs"
    assert meta.extracted_fields["full_name"].value == "Ramesh Kumar"
    assert meta.extracted_fields["annual_income"].value == "150000"
    assert meta.issue_date == "2026-03-01"
    assert meta.valid_until == "2027-03-31"

    # Retrieve binary from MinIO and verify SHA-256 matches
    fetched_meta, fetched_bytes = await service.fetch_document_content(meta.document_id, "cit-1")
    assert fetched_meta.document_id == meta.document_id
    assert fetched_bytes == pdf_bytes


@pytest.mark.asyncio
async def test_valid_image_upload_and_reuse_deduplication():
    stub = StubOCRProvider(
        text="CASTE CERTIFICATE\nName: Aarav Patel\nCategory: SC\nCertificate No: CAST-GJ-2025-100\nIssue Date: 12/04/2025",
        confidence=0.91,
    )
    service = _build_service(stub)
    jpeg_bytes = _make_jpeg_bytes()

    meta1, reused1 = await service.upload_document(
        citizen_id="cit-2",
        filename="caste.jpg",
        content_type="image/jpeg",
        document_bytes=jpeg_bytes,
    )
    meta2, reused2 = await service.upload_document(
        citizen_id="cit-2",
        filename="caste_copy.jpg",
        content_type="image/jpeg",
        document_bytes=jpeg_bytes,
    )

    assert reused1 is False
    assert reused2 is True
    assert meta2.document_id == meta1.document_id
    assert meta1.doc_type == DocumentType.CASTE_CERTIFICATE


@pytest.mark.asyncio
async def test_invalid_file_rejections():
    service = _build_service()

    # Empty file
    with pytest.raises(DocumentValidationError) as exc_empty:
        await service.upload_document("cit-1", "empty.pdf", "application/pdf", b"")
    assert exc_empty.value.status_code == 400

    # Unsupported MIME
    with pytest.raises(DocumentValidationError) as exc_mime:
        await service.upload_document("cit-1", "script.exe", "application/x-msdownload", b"MZ12345")
    assert exc_mime.value.status_code == 415

    # Spoofed magic bytes (claims PDF, actually plain text)
    with pytest.raises(DocumentValidationError) as exc_magic:
        await service.upload_document("cit-1", "fake.pdf", "application/pdf", b"Not a real PDF!")
    assert exc_magic.value.status_code == 415

    # Oversized file (> 10 MB)
    oversized = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 50))
    with pytest.raises(DocumentValidationError) as exc_big:
        await service.upload_document("cit-1", "huge.pdf", "application/pdf", oversized)
    assert exc_big.value.status_code == 413


@pytest.mark.asyncio
async def test_low_confidence_flags_uncertain_and_missing_fields_then_confirm():
    stub = StubOCRProvider(
        text="7/12 LAND RECORD\nName: Ramesh Kumar\nSurvey No: 45/A-KHASRA",
        confidence=0.82,
        regions=[
            {"text": "Name: Ramesh Kumar", "confidence": 0.58, "bbox": [0.1, 0.2, 0.6, 0.3]},
            {"text": "Survey No: 45/A-KHASRA", "confidence": 0.90, "bbox": [0.1, 0.4, 0.7, 0.5]},
        ],
    )
    service = _build_service(stub)
    png_bytes = _make_png_bytes()

    meta, _ = await service.upload_document(
        citizen_id="cit-3",
        filename="satbara.png",
        content_type="image/png",
        document_bytes=png_bytes,
    )

    assert meta.doc_type == DocumentType.LAND_RECORD
    assert meta.needs_user_confirmation is True
    assert meta.status == DocumentStatus.NEEDS_CONFIRMATION
    assert "full_name" in meta.unclear_fields
    assert "land_area_acres" in meta.missing_fields

    confirmed = service.confirm_document_data(
        document_id=meta.document_id,
        citizen_id="cit-3",
        confirmed_fields={"full_name": "Ramesh Kumar", "land_area_acres": "2.0 acres"},
    )
    assert confirmed.status == DocumentStatus.CONFIRMED
    assert confirmed.needs_user_confirmation is False
    assert confirmed.is_authenticity_verified is False
    assert confirmed.confirmed_fields["land_area_acres"] == "2.0 acres"


@pytest.mark.asyncio
async def test_cross_document_consistency_and_aadhaar_masking():
    service = _build_service()

    aadhaar_pdf = _make_pdf_bytes(
        "UIDAI AADHAAR\n"
        "Name: Sunita Sharma\n"
        "DOB: 20/11/1991\n"
        "Address: Plot 18, Jaipur, Rajasthan - 302029\n"
        "1234 5678 9012\n"
    )
    doc1, _ = await service.upload_document("cit-4", "aadhaar.pdf", "application/pdf", aadhaar_pdf)
    assert doc1.extracted_fields["certificate_number"].value == "XXXX-XXXX-9012"

    # Second document with a conflicting name & DOB
    domicile_pdf = _make_pdf_bytes(
        "DOMICILE CERTIFICATE\n"
        "Certificate No: DOM-RJ-2026-11\n"
        "Name: Sangeeta Verma\n"
        "DOB: 01/01/1988\n"
        "Address: Jaipur, Rajasthan\n"
        "Issue Date: 10/02/2026\n"
    )
    doc2, _ = await service.upload_document("cit-4", "domicile.pdf", "application/pdf", domicile_pdf)
    assert len(doc2.consistency_issues) >= 2
    assert any(issue.field_name == "full_name" for issue in doc2.consistency_issues)
    assert any(issue.field_name == "date_of_birth" for issue in doc2.consistency_issues)


@pytest.mark.asyncio
async def test_ownership_enforcement_and_deletion():
    service = _build_service()
    pdf_bytes = _make_pdf_bytes("BANK PASSBOOK\nName: Mohan\nAccount No: 123456789012\nIFSC: SBIN0001234")
    meta, _ = await service.upload_document("owner-a", "passbook.pdf", "application/pdf", pdf_bytes)
    assert meta.doc_type == DocumentType.BANK_PASSBOOK
    assert meta.extracted_fields["certificate_number"].value == "XXXX9012"

    with pytest.raises(DocumentAccessDeniedError):
        service.get_document_metadata(meta.document_id, "intruder-b")

    with pytest.raises(DocumentAccessDeniedError):
        await service.delete_document(meta.document_id, "intruder-b")

    deleted, storage_deleted = await service.delete_document(meta.document_id, "owner-a")
    assert deleted is True
    assert storage_deleted is True


def test_pii_log_redaction():
    raw = "Bearer eyJhbGciOiJIUzI1NiJ9.secret Aadhaar 1234 5678 9012 PAN ABCDE1234F X-Amz-Signature=deadbeef"
    scrubbed = redact_message(raw)
    assert "1234 5678 9012" not in scrubbed
    assert "ABCDE1234F" not in scrubbed
    assert "eyJhbGciOiJIUzI1NiJ9" not in scrubbed
    assert "deadbeef" not in scrubbed
    assert redact_value("presigned_url", "https://minio/bucket/key?X-Amz-Signature=abc") == "***REDACTED***"


def test_production_rejects_default_aadhaar_hmac_secret():
    from pydantic import SecretStr, ValidationError

    from app.config.settings import AppSettings, DocumentVaultSettings, Settings

    with pytest.raises(ValidationError):
        Settings(app=AppSettings(app_env="production"))

    prod_settings = Settings(
        app=AppSettings(app_env="production"),
        document_vault=DocumentVaultSettings(
            aadhaar_hmac_secret=SecretStr("strong-prod-hmac-secret-value-987654321")
        ),
    )
    assert prod_settings.app.app_env == "production"
