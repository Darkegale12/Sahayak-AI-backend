"""
Sahayak AI Engine — OCR Output, Confidence & Cross-Document Validator.

Layer:
    Core → OCR → Validation

Responsibility:
    Evaluates document and field-level OCR confidence scores, flags missing or
    uncertain fields for citizen confirmation, and runs cross-document
    consistency checks across a citizen's vault.
    Never treats OCR extraction as proof that a document is authentic.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Literal

from app.observability.logging import get_logger
from app.schemas.documents import ConsistencyIssue, DocumentField, DocumentType

logger = get_logger(__name__)


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", name.lower())).strip()


def _field_value_from_record(doc_record: dict[str, Any], field_name: str) -> str | None:
    """Read confirmed value first, then extracted field value from a stored document dict."""
    confirmed = doc_record.get("confirmed_fields") or {}
    if field_name in confirmed and confirmed[field_name] not in (None, ""):
        return str(confirmed[field_name])

    extracted = doc_record.get("extracted_fields") or {}
    field_obj = extracted.get(field_name)
    if isinstance(field_obj, dict) and field_obj.get("value"):
        return str(field_obj["value"])
    return None


class OCRValidator:
    """Evaluates extraction quality, confidence scores, and cross-document consistency."""

    def __init__(self, min_confidence_threshold: float = 0.75) -> None:
        self._threshold = min_confidence_threshold

    @property
    def threshold(self) -> float:
        return self._threshold

    def validate_extraction(
        self,
        extraction_result: dict[str, Any],
        fields: list[DocumentField] | None = None,
        missing_fields: list[str] | None = None,
        quality_issues: list[str] | None = None,
    ) -> dict[str, Any]:
        """Inspect document and field-level confidence scores and add confirmation flags."""
        fields = fields or []
        missing_fields = missing_fields or []
        quality_issues = quality_issues or []

        raw_overall = float(extraction_result.get("confidence", 0.0))
        if fields:
            avg_field_conf = sum(f.confidence for f in fields) / len(fields)
            overall_confidence = round((raw_overall + avg_field_conf) / 2, 4) if raw_overall > 0 else round(avg_field_conf, 4)
        else:
            overall_confidence = round(raw_overall, 4)

        unclear_fields = [f.field_name for f in fields if f.confidence < self._threshold]
        for f in fields:
            f.needs_review = f.confidence < self._threshold

        warnings: list[str] = list(extraction_result.get("warnings", []))
        if overall_confidence < self._threshold:
            warnings.append(
                f"OCR overall confidence ({overall_confidence:.2f}) is below threshold ({self._threshold:.2f}). Citizen confirmation required."
            )
            logger.warning("ocr_low_confidence_flagged", confidence=overall_confidence, threshold=self._threshold)

        if unclear_fields:
            warnings.append(
                f"Uncertain extracted fields require citizen confirmation: {', '.join(unclear_fields)}."
            )

        if missing_fields:
            warnings.append(
                f"Expected fields not detected via OCR: {', '.join(missing_fields)}."
            )

        needs_confirmation = (
            overall_confidence < self._threshold
            or bool(unclear_fields)
            or bool(missing_fields)
            or bool(quality_issues)
        )

        return {
            "is_valid": bool(extraction_result.get("text") or extraction_result.get("full_text") or fields),
            "overall_confidence": overall_confidence,
            "needs_user_confirmation": needs_confirmation,
            "unclear_fields": unclear_fields,
            "missing_fields": missing_fields,
            "quality_issues": quality_issues,
            "warnings": warnings,
            "extraction": extraction_result,
            "authenticity_disclaimer": (
                "OCR extraction reads uploaded text only and does NOT verify government document authenticity."
            ),
        }

    def check_cross_document_consistency(
        self,
        current_document_id: str,
        current_doc_type: DocumentType,
        current_fields: dict[str, Any],
        existing_documents: list[dict[str, Any]],
    ) -> list[ConsistencyIssue]:
        """Compare key citizen attributes across existing documents to flag mismatches."""
        issues: list[ConsistencyIssue] = []

        cur_name = current_fields.get("full_name")
        cur_dob = current_fields.get("date_of_birth")
        cur_category = current_fields.get("caste_category")

        for other in existing_documents:
            other_id = str(other.get("document_id", ""))
            if not other_id or other_id == current_document_id or other.get("status") == "deleted":
                continue

            other_type = str(other.get("doc_type", "other"))

            # 1. Name consistency check
            other_name = _field_value_from_record(other, "full_name")
            if cur_name and other_name:
                n1 = _normalize_name(str(cur_name))
                n2 = _normalize_name(other_name)
                if n1 and n2 and n1 != n2:
                    ratio = SequenceMatcher(None, n1, n2).ratio()
                    severity: Literal["warning", "conflict"] = "conflict" if ratio < 0.75 else "warning"
                    issues.append(
                        ConsistencyIssue(
                            field_name="full_name",
                            severity=severity,
                            current_document_id=current_document_id,
                            conflicting_document_id=other_id,
                            current_value=str(cur_name),
                            other_value=other_name,
                            message=(
                                f"Name '{cur_name}' on {current_doc_type.value} differs from "
                                f"'{other_name}' on {other_type}."
                            ),
                        )
                    )

            # 2. Date of birth consistency check
            other_dob = _field_value_from_record(other, "date_of_birth")
            if cur_dob and other_dob and str(cur_dob).strip() != other_dob.strip():
                issues.append(
                    ConsistencyIssue(
                        field_name="date_of_birth",
                        severity="conflict",
                        current_document_id=current_document_id,
                        conflicting_document_id=other_id,
                        current_value=str(cur_dob),
                        other_value=other_dob,
                        message=(
                            f"Date of birth '{cur_dob}' on {current_doc_type.value} conflicts with "
                            f"'{other_dob}' on {other_type}."
                        ),
                    )
                )

            # 3. Caste / social category consistency check
            other_category = _field_value_from_record(other, "caste_category")
            if (
                cur_category
                and other_category
                and str(cur_category).strip().upper() != other_category.strip().upper()
            ):
                issues.append(
                    ConsistencyIssue(
                        field_name="caste_category",
                        severity="conflict",
                        current_document_id=current_document_id,
                        conflicting_document_id=other_id,
                        current_value=str(cur_category),
                        other_value=other_category,
                        message=(
                            f"Caste/category '{cur_category}' on {current_doc_type.value} conflicts with "
                            f"'{other_category}' on {other_type}."
                        ),
                    )
                )

        return issues
