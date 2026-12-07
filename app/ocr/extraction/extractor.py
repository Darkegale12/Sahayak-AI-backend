"""
Sahayak AI Engine — OCR Text Extractor & Structured Field Parser.

Layer:
    Core → OCR → Extraction

Responsibility:
    Runs OCR extraction via OCRProvider, classifies uploaded citizen documents
    into supported categories, extracts normalized structured fields with
    per-field confidence scores, and masks sensitive identifiers like Aadhaar.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.observability.logging import get_logger
from app.providers.base import OCRProvider
from app.schemas.documents import DocumentField, DocumentType

logger = get_logger(__name__)

# Expected core fields per document type for missing-field detection
EXPECTED_FIELDS_BY_TYPE: dict[DocumentType, list[str]] = {
    DocumentType.AADHAAR: ["full_name", "date_of_birth", "address", "certificate_number"],
    DocumentType.INCOME_CERTIFICATE: ["full_name", "annual_income", "certificate_number", "issue_date"],
    DocumentType.CASTE_CERTIFICATE: ["full_name", "caste_category", "certificate_number", "issue_date"],
    DocumentType.DOMICILE_CERTIFICATE: ["full_name", "address", "certificate_number", "issue_date"],
    DocumentType.RATION_CARD: ["full_name", "address", "certificate_number"],
    DocumentType.LAND_RECORD: ["full_name", "certificate_number", "land_area_acres"],
    DocumentType.BANK_PASSBOOK: ["full_name", "certificate_number", "ifsc_code"],
    DocumentType.DISABILITY_CERTIFICATE: ["full_name", "certificate_number", "disability_percentage", "issue_date"],
    DocumentType.EDUCATION_CERTIFICATE: ["full_name", "certificate_number", "institution_name", "issue_date"],
}

_CLASSIFICATION_KEYWORDS: dict[DocumentType, tuple[str, ...]] = {
    DocumentType.AADHAAR: ("aadhaar", "uidai", "unique identification", "mera aadhaar", "year of birth", "yob"),
    DocumentType.INCOME_CERTIFICATE: ("income certificate", "annual income", "family income", "aay praman", "tehsildar"),
    DocumentType.CASTE_CERTIFICATE: ("caste certificate", "jati praman", "scheduled caste", "scheduled tribe", "other backward", "obc", "ews certificate"),
    DocumentType.DOMICILE_CERTIFICATE: ("domicile", "residence certificate", "niwas praman", "resident of"),
    DocumentType.RATION_CARD: ("ration card", "antodaya", "bpl", "apl", "nfsa", "fair price"),
    DocumentType.LAND_RECORD: ("7/12", "satbara", "khasra", "khatauni", "jamabandi", "ror", "land record", "survey no"),
    DocumentType.BANK_PASSBOOK: ("passbook", "ifsc", "account no", "bank of", "state bank", "branch code"),
    DocumentType.DISABILITY_CERTIFICATE: ("disability", "udid", "divyang", "benchmark disability", "handicapped"),
    DocumentType.EDUCATION_CERTIFICATE: ("marksheet", "mark sheet", "board of secondary", "university", "bonafide", "degree", "cgpa", "percentage"),
    DocumentType.PAN: ("income tax department", "permanent account number", "pan card"),
    DocumentType.VOTER_ID: ("election commission", "epic", "elector photo identity"),
}


def _normalize_date(raw_date: str) -> str:
    """Normalize common Indian document date formats into ISO YYYY-MM-DD when possible."""
    cleaned = raw_date.strip().replace(".", "/").replace("-", "/")
    for fmt in ("%d/%m/%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw_date.strip()


def _mask_aadhaar(raw_digits: str) -> str:
    """Mask 12-digit Aadhaar number leaving only last 4 digits visible."""
    digits = re.sub(r"\D", "", raw_digits)
    if len(digits) == 12:
        return f"XXXX-XXXX-{digits[-4:]}"
    return raw_digits.strip()


class OCRExtractor:
    """Text detection, document classification, and structured field extractor."""

    def __init__(self, ocr_provider: OCRProvider) -> None:
        self._provider = ocr_provider

    async def extract_text_from_bytes(
        self, document_bytes: bytes, is_pdf: bool = False
    ) -> dict[str, Any]:
        """Run OCR extraction using the configured OCR provider."""
        logger.info("ocr_extraction_started", is_pdf=is_pdf, size=len(document_bytes))
        if is_pdf:
            return await self._provider.extract_from_pdf(document_bytes)
        return await self._provider.extract_text(document_bytes)

    def classify_document(
        self,
        text: str,
        filename: str = "",
        expected_type: DocumentType | None = None,
    ) -> tuple[DocumentType, float]:
        """Classify a document into one of the supported categories."""
        combined = f"{filename} {text}".lower()
        scores: dict[DocumentType, int] = {}

        for doc_type, keywords in _CLASSIFICATION_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in combined)
            if hits > 0:
                scores[doc_type] = hits

        if scores:
            best_type = max(scores, key=lambda dt: scores[dt])
            best_hits = scores[best_type]
            if expected_type and expected_type != DocumentType.UNKNOWN and expected_type in scores:
                # Honor user hint when keywords also support it
                best_type = expected_type
                best_hits = max(best_hits, scores[expected_type])
            conf = min(0.97, 0.62 + 0.12 * best_hits)
            return best_type, round(conf, 4)

        if expected_type and expected_type != DocumentType.UNKNOWN:
            return expected_type, 0.60

        return DocumentType.OTHER, 0.45

    def _find_region_confidence(
        self,
        match_text: str,
        regions: list[dict[str, Any]],
        fallback_confidence: float,
    ) -> tuple[float, list[float] | None]:
        """Match an extracted value or line against OCR regions to obtain field-level confidence."""
        needle = match_text.strip().lower()
        if not needle or not regions:
            return fallback_confidence, None

        for region in regions:
            r_text = str(region.get("text", "")).lower()
            if needle in r_text or any(tok in r_text for tok in needle.split()[:2] if len(tok) > 2):
                conf = float(region.get("confidence", fallback_confidence))
                bbox = region.get("bbox")
                return round(conf, 4), bbox
        return fallback_confidence, None

    def extract_structured_fields(
        self,
        text: str,
        doc_type: DocumentType,
        regions: list[dict[str, Any]] | None = None,
        ocr_confidence: float = 0.0,
        confidence_threshold: float = 0.75,
    ) -> tuple[list[DocumentField], list[str], list[str]]:
        """Extract structured fields, missing fields, and unclear fields from OCR text."""
        regions = regions or []
        base_conf = max(0.0, min(1.0, float(ocr_confidence)))
        extracted: dict[str, DocumentField] = {}

        def add_field(
            name: str,
            value: str,
            match_snippet: str,
            format_boost: float = 0.0,
            source: str = "ocr",
        ) -> None:
            cleaned_val = value.strip(" :-\n\t")
            if not cleaned_val:
                return
            reg_conf, bbox = self._find_region_confidence(match_snippet, regions, base_conf)
            score = round(max(0.0, min(1.0, reg_conf + format_boost)), 4)
            extracted[name] = DocumentField(
                field_name=name,
                value=cleaned_val,
                confidence=score,
                bounding_box=bbox,
                needs_review=score < confidence_threshold,
                source=source,
            )

        # 1. Full name
        name_match = re.search(
            r"(?:full\s*name|applicant\s*name|holder\s*name|name\s*of\s*(?:holder|student|farmer|citizen)|name)\s*[:\-]\s*([A-Za-z][A-Za-z .']{2,60})",
            text,
            re.IGNORECASE,
        )
        if name_match:
            add_field("full_name", name_match.group(1).splitlines()[0], name_match.group(0))

        # 2. Date of birth
        dob_match = re.search(
            r"(?:date\s*of\s*birth|d\.?o\.?b\.?|birth\s*date)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4}|\d{4}[/-]\d{2}[/-]\d{2})",
            text,
            re.IGNORECASE,
        )
        if dob_match:
            add_field("date_of_birth", _normalize_date(dob_match.group(1)), dob_match.group(0), format_boost=0.03)

        # 3. Address
        addr_match = re.search(
            r"(?:permanent\s*address|residential\s*address|address)\s*[:\-]\s*([^\n]{6,180})",
            text,
            re.IGNORECASE,
        )
        if addr_match:
            add_field("address", addr_match.group(1), addr_match.group(0))

        # 4. Issue date & Expiry date
        issue_match = re.search(
            r"(?:issue\s*date|date\s*of\s*issue|issued\s*on)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4}|\d{4}[/-]\d{2}[/-]\d{2})",
            text,
            re.IGNORECASE,
        )
        if issue_match:
            add_field("issue_date", _normalize_date(issue_match.group(1)), issue_match.group(0), format_boost=0.02)

        expiry_match = re.search(
            r"(?:expiry\s*date|valid\s*(?:upto|up\s*to|till|until))\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4}|\d{4}[/-]\d{2}[/-]\d{2})",
            text,
            re.IGNORECASE,
        )
        if expiry_match:
            add_field("expiry_date", _normalize_date(expiry_match.group(1)), expiry_match.group(0), format_boost=0.02)

        # 5. Annual income
        income_match = re.search(
            r"(?:annual\s*(?:family\s*)?income|certified\s*income|family\s*income|income)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
            text,
            re.IGNORECASE,
        )
        if income_match:
            numeric_income = income_match.group(1).replace(",", "")
            add_field("annual_income", numeric_income, income_match.group(0), format_boost=0.03)

        # 6. Caste / social category
        caste_match = re.search(
            r"(?:caste\s*/?\s*category|social\s*category|category|caste)\s*[:\-]\s*(SC|ST|OBC|EWS|General|NT|VJNT|SBC|[A-Za-z ()-]{2,30})",
            text,
            re.IGNORECASE,
        )
        if caste_match:
            add_field("caste_category", caste_match.group(1).splitlines()[0], caste_match.group(0))

        # 7. Certificate / Document / Survey / Account numbers (with Aadhaar masking)
        if doc_type == DocumentType.AADHAAR:
            aadhaar_match = re.search(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b", text)
            if aadhaar_match:
                masked = _mask_aadhaar(aadhaar_match.group(1))
                add_field("certificate_number", masked, aadhaar_match.group(0), format_boost=0.03)
            else:
                masked_match = re.search(r"\b([Xx]{4}[\s-]?[Xx]{4}[\s-]?\d{4})\b", text)
                if masked_match:
                    add_field("certificate_number", masked_match.group(1).upper(), masked_match.group(0))

        cert_match = re.search(
            r"(?:certificate\s*no\.?|cert(?:ificate)?\s*number|registration\s*no\.?|ration\s*card\s*no\.?|udid\s*no\.?|survey\s*/?\s*khasra\s*no\.?|khasra\s*no\.?|account\s*no\.?|roll\s*no\.?|enrollment\s*no\.?|id)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{3,30})",
            text,
            re.IGNORECASE,
        )
        if cert_match and "certificate_number" not in extracted:
            raw_id = cert_match.group(1).strip()
            # Mask if it looks like a 12-digit Aadhaar or long account number
            digits_only = re.sub(r"\D", "", raw_id)
            if doc_type == DocumentType.AADHAAR and len(digits_only) == 12:
                raw_id = _mask_aadhaar(digits_only)
            elif doc_type == DocumentType.BANK_PASSBOOK and len(digits_only) >= 9:
                raw_id = f"XXXX{digits_only[-4:]}"
            add_field("certificate_number", raw_id, cert_match.group(0), format_boost=0.02)

        # 8. Domain-specific fields (IFSC, Land area, Disability %, Institution)
        ifsc_match = re.search(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", text)
        if ifsc_match:
            add_field("ifsc_code", ifsc_match.group(1), ifsc_match.group(0), format_boost=0.04)

        land_match = re.search(
            r"(?:land\s*(?:area|holding)|area)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(acres?|hectares?|ha)",
            text,
            re.IGNORECASE,
        )
        if land_match:
            add_field("land_area_acres", f"{land_match.group(1)} {land_match.group(2)}", land_match.group(0))

        dis_match = re.search(r"(\d{1,3})\s*%\s*(?:disability|impairment)", text, re.IGNORECASE)
        if dis_match:
            add_field("disability_percentage", f"{dis_match.group(1)}%", dis_match.group(0))

        inst_match = re.search(
            r"(?:institution|college|university|school|board)\s*[:\-]\s*([A-Za-z0-9 ,.&'-]{3,80})",
            text,
            re.IGNORECASE,
        )
        if inst_match:
            add_field("institution_name", inst_match.group(1).splitlines()[0], inst_match.group(0))

        auth_match = re.search(
            r"(?:issuing\s*authority|issued\s*by)\s*[:\-]\s*([A-Za-z0-9 ,.&'-]{3,80})",
            text,
            re.IGNORECASE,
        )
        if auth_match:
            add_field("issuing_authority", auth_match.group(1).splitlines()[0], auth_match.group(0))

        # Missing and unclear fields
        expected = EXPECTED_FIELDS_BY_TYPE.get(doc_type, ["full_name", "certificate_number"])
        missing_fields = [f for f in expected if f not in extracted]
        unclear_fields = [f.field_name for f in extracted.values() if f.needs_review]

        return list(extracted.values()), missing_fields, unclear_fields
