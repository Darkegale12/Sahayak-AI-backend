"""
Citizen AI Engine — OCR Output & Confidence Validator.

Layer:
    Core → OCR → Validation

Responsibility:
    Evaluates OCR output confidence scores and flags low-confidence extractions
    for citizen verification.
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class OCRValidator:
    """Evaluates extraction quality and confidence scores."""

    def __init__(self, min_confidence_threshold: float = 0.75) -> None:
        self._threshold = min_confidence_threshold

    def validate_extraction(self, extraction_result: dict[str, Any]) -> dict[str, Any]:
        """Inspect confidence score and add warnings/user review flags if below threshold."""
        confidence = extraction_result.get("confidence", 0.0)
        is_low_confidence = confidence < self._threshold

        warnings = []
        if is_low_confidence:
            warnings.append(
                f"OCR overall confidence ({confidence:.2f}) is below threshold ({self._threshold:.2f}). Citizen verification required."
            )
            logger.warning("ocr_low_confidence_flagged", confidence=confidence, threshold=self._threshold)

        return {
            "is_valid": True,
            "overall_confidence": confidence,
            "needs_user_confirmation": is_low_confidence,
            "warnings": warnings,
            "extraction": extraction_result,
        }
