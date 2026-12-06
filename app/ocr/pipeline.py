"""
Sahayak AI Engine — Master Document Processing Pipeline.

Layer:
    Core → OCR

Responsibility:
    Coordinates preprocessing, OCR text extraction, document classification,
    structured field extraction, field-level confidence validation, missing/unclear
    field detection, and cross-document consistency checks.
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator
from app.schemas.documents import DocumentType

logger = get_logger(__name__)


class DocumentProcessingPipeline:
    """Master pipeline for end-to-end document intelligence."""

    def __init__(
        self,
        preprocessor: DocumentPreprocessor,
        extractor: OCRExtractor,
        validator: OCRValidator,
    ) -> None:
        self._preprocessor = preprocessor
        self._extractor = extractor
        self._validator = validator

    async def process_document(
        self,
        document_bytes: bytes,
        filename: str,
        content_type: str,
        expected_type: DocumentType | None = None,
        existing_documents: list[dict[str, Any]] | None = None,
        document_id: str = "pending",
    ) -> dict[str, Any]:
        """Execute full document processing pipeline without persisting authenticity claims."""
        logger.info("processing_document_started", filename=filename, content_type=content_type)

        is_pdf = "pdf" in content_type.lower() or filename.lower().endswith(".pdf")

        # 1. Preprocess
        quality_issues: list[str] = []
        if is_pdf:
            processed_bytes = document_bytes
        else:
            processed_bytes, quality_issues = await self._preprocessor.preprocess_image_with_report(
                document_bytes
            )

        # 2. Raw OCR text extraction
        extraction_result = await self._extractor.extract_text_from_bytes(processed_bytes, is_pdf=is_pdf)
        raw_text = str(extraction_result.get("full_text") or extraction_result.get("text") or "")
        regions = extraction_result.get("regions", [])
        raw_confidence = float(extraction_result.get("confidence", 0.0))

        # 3. Document classification
        doc_type, classification_confidence = self._extractor.classify_document(
            raw_text, filename=filename, expected_type=expected_type
        )

        # 4. Structured field extraction
        fields, missing_fields, _ = self._extractor.extract_structured_fields(
            raw_text,
            doc_type=doc_type,
            regions=regions,
            ocr_confidence=raw_confidence,
            confidence_threshold=self._validator.threshold,
        )

        # 5. Field-level and overall confidence validation
        validated = self._validator.validate_extraction(
            extraction_result,
            fields=fields,
            missing_fields=missing_fields,
            quality_issues=quality_issues,
        )

        # 6. Cross-document consistency check
        field_map = {f.field_name: f.value for f in fields}
        consistency_issues = self._validator.check_cross_document_consistency(
            current_document_id=document_id,
            current_doc_type=doc_type,
            current_fields=field_map,
            existing_documents=existing_documents or [],
        )
        if consistency_issues:
            validated["needs_user_confirmation"] = True
            validated["warnings"].append(
                f"Detected {len(consistency_issues)} cross-document consistency issue(s)."
            )

        validated["document_type"] = doc_type.value
        validated["classification_confidence"] = classification_confidence
        validated["fields"] = [f.model_dump() for f in fields]
        validated["raw_text"] = raw_text
        validated["consistency_issues"] = [issue.model_dump() for issue in consistency_issues]

        logger.info(
            "processing_document_completed",
            filename=filename,
            doc_type=doc_type.value,
            confidence=validated["overall_confidence"],
            needs_confirmation=validated["needs_user_confirmation"],
        )

        return validated
