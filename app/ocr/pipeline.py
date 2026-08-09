"""
Citizen AI Engine — Master Document Processing Pipeline.

Layer:
    Core → OCR

Responsibility:
    Coordinates file validation, preprocessing, OCR text extraction, field extraction,
    and confidence validation for citizen documents (Aadhaar, PAN, Income Cert, etc.).
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator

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
        self, document_bytes: bytes, filename: str, content_type: str
    ) -> dict[str, Any]:
        """Execute full document processing pipeline."""
        logger.info("processing_document_started", filename=filename, content_type=content_type)

        is_pdf = "pdf" in content_type.lower() or filename.lower().endswith(".pdf")

        # 1. Preprocess
        if is_pdf:
            processed_bytes = document_bytes
        else:
            processed_bytes = await self._preprocessor.preprocess_image(document_bytes)

        # 2. Extract
        extraction_result = await self._extractor.extract_text_from_bytes(processed_bytes, is_pdf=is_pdf)

        # 3. Validate Confidence
        validated = self._validator.validate_extraction(extraction_result)

        logger.info(
            "processing_document_completed",
            filename=filename,
            confidence=validated["overall_confidence"],
            needs_confirmation=validated["needs_user_confirmation"],
        )

        return validated
