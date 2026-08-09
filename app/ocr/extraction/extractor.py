"""
Citizen AI Engine — OCR Text Extractor.

Layer:
    Core → OCR → Extraction

Responsibility:
    Extracted text & layout detection using PaddleOCR or provider fallback.
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger
from app.providers.base import OCRProvider

logger = get_logger(__name__)


class OCRExtractor:
    """Text detection and recognition engine."""

    def __init__(self, ocr_provider: OCRProvider) -> None:
        self._provider = ocr_provider

    async def extract_text_from_bytes(self, document_bytes: bytes, is_pdf: bool = False) -> dict[str, Any]:
        """Run OCR extraction using the configured OCR provider."""
        logger.info("ocr_extraction_started", is_pdf=is_pdf, size=len(document_bytes))

        if is_pdf:
            return await self._provider.extract_from_pdf(document_bytes)
        return await self._provider.extract_text(document_bytes)
