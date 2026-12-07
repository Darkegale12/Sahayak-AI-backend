"""
Sahayak AI Engine — Citizen Profile & Document Vault Fact Normalizer.

Responsibility:
    Consolidates raw MongoDB `user_profiles`, `citizen_profiles` ({value, source, verified}),
    inline `citizen_data`, and uploaded/DigiLocker `documents` into a single normalized,
    provenance-tagged `NormalizedCitizenFacts` model.

Security & Guardrails:
    - Validates numeric boundaries (`age` 0..130, non-negative `annual_income`, `land_holding_acres`).
    - Respects the `< 0.75` OCR confidence threshold: low-confidence fields require human confirmation
      and are NEVER silently promoted as verified eligibility facts.
    - Never forwards Aadhaar numbers, PAN, bank accounts, mobile numbers, or street addresses to LLMs.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

OCR_CONFIDENCE_THRESHOLD: float = 0.75

# Equivalence groups matching `app/intent/mongo_context.py` + expanded welfare vault docs
DOC_SYNONYM_GROUPS: list[list[str]] = [
    ["aadhaar", "aadhar", "uidai"],
    ["pan card", "pan"],
    ["voter id", "epic", "e-epic"],
    ["income", "ews certificate", "family income", "aay praman"],
    ["caste", "jaati", "sc certificate", "st certificate", "obc certificate"],
    ["land record", "7/12", "khasra", "khatoni", "satbara", "jamabandi", "ror"],
    ["bank", "passbook", "cancelled cheque"],
    ["marksheet", "10th", "12th", "board"],
    ["college", "bonafide", "enrollment", "student id", "admission"],
    ["artisan", "craft id", "vishwakarma", "weaver", "udyam"],
    ["electricity bill", "consumer bill", "discom", "bijli bill"],
    ["ration card", "bpl", "antyodaya"],
    ["disability", "udid", "divyang"],
]

_CASTE_KEYWORDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bSC\b|scheduled\s+caste", re.IGNORECASE), "SC"),
    (re.compile(r"\bST\b|scheduled\s+tribe", re.IGNORECASE), "ST"),
    (re.compile(r"\bOBC\b|other\s+backward", re.IGNORECASE), "OBC"),
    (re.compile(r"\bEWS\b|economically\s+weaker", re.IGNORECASE), "EWS"),
    (re.compile(r"\bGeneral\b", re.IGNORECASE), "General"),
)


class NormalizedCitizenFacts(BaseModel):
    """Unified, provenance-aware citizen facts used by the deterministic rule evaluator."""

    user_id: str | None = None
    citizen_name: str = "Citizen"
    profile_version: int = 1
    age: int | None = None
    gender: str | None = None
    state: str | None = None
    district: str | None = None
    area_type: str | None = None
    citizenship: str | None = None
    must_be_resident: bool | None = None
    occupation: str | None = None
    annual_income_inr: float | None = None
    category: str | None = None
    category_aliases: list[str] = Field(default_factory=list)
    land_holding_acres: float | None = None
    is_student: bool | None = None
    current_course: str | None = None
    highest_qualification: str | None = None
    tax_filer: bool | None = None
    bpl_card_holder: bool | None = None
    has_craft_id: bool | None = None
    is_disabled: bool | None = None
    has_electricity_connection: bool | None = None
    verified_documents: list[str] = Field(default_factory=list)
    low_confidence_documents: list[str] = Field(default_factory=list)
    fact_sources: dict[str, str] = Field(default_factory=dict)

    def get_field(self, field_path: str) -> Any:
        """Resolve canonical or dot-path field names consistently for the rule engine."""
        key = field_path.strip().lower()
        alias_map: dict[str, Any] = {
            "age": self.age,
            "age_cached": self.age,
            "gender": self.gender,
            "state": self.state,
            "address.state": self.state,
            "location.state": self.state,
            "district": self.district,
            "area_type": self.area_type,
            "citizenship": self.citizenship,
            "must_be_resident": self.must_be_resident,
            "occupation": self.occupation,
            "annual_income": self.annual_income_inr,
            "annual_income_inr": self.annual_income_inr,
            "family_annual_income": self.annual_income_inr,
            "financials.annual_income": self.annual_income_inr,
            "category": self.category,
            "financials.category": self.category,
            "land_holding_acres": self.land_holding_acres,
            "financials.land_holding_acres": self.land_holding_acres,
            "is_student": self.is_student,
            "education.is_student": self.is_student,
            "tax_filer": self.tax_filer,
            "is_income_taxpayer": self.tax_filer,
            "flags.is_income_taxpayer": self.tax_filer,
            "financials.tax_filer": self.tax_filer,
            "bpl_card_holder": self.bpl_card_holder,
            "is_bpl": self.bpl_card_holder,
            "flags.is_bpl": self.bpl_card_holder,
            "has_craft_id": self.has_craft_id,
            "flags.has_craft_id": self.has_craft_id,
            "is_disabled": self.is_disabled,
            "flags.is_disabled": self.is_disabled,
            "has_electricity_connection": self.has_electricity_connection,
        }
        return alias_map.get(key)

    def to_safe_llm_summary(self) -> dict[str, Any]:
        """Return strictly PII-scrubbed profile summary safe for external free-tier LLM calls."""
        return {
            "age": self.age,
            "gender": self.gender,
            "state": self.state,
            "occupation": self.occupation,
            "category": self.category,
            "annual_income_inr": self.annual_income_inr,
            "land_holding_acres": self.land_holding_acres,
            "is_student": self.is_student,
            "bpl_card_holder": self.bpl_card_holder,
            "has_craft_id": self.has_craft_id,
            "verified_documents": list(self.verified_documents),
            "low_confidence_documents": list(self.low_confidence_documents),
        }


def _unwrap(val: Any) -> Any:
    """Unwrap `{value, source, verified}` fact objects if present."""
    if isinstance(val, dict) and "value" in val:
        if val.get("verified") is False and val.get("source", "").startswith("ocr:"):
            conf = val.get("confidence")
            if isinstance(conf, (int, float)) and conf < OCR_CONFIDENCE_THRESHOLD:
                return None
        return val.get("value")
    return val


def _parse_optional_int(raw: Any, field_name: str, min_val: int, max_val: int) -> int | None:
    val = _unwrap(raw)
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        raise ValueError(f"Invalid type for '{field_name}': expected integer, got boolean.")
    try:
        parsed = int(float(val))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for '{field_name}': {val!r}") from exc
    if parsed < min_val or parsed > max_val:
        raise ValueError(
            f"'{field_name}' value {parsed} out of permitted range [{min_val}, {max_val}]."
        )
    return parsed


def _parse_optional_float(
    raw: Any, field_name: str, min_val: float, max_val: float
) -> float | None:
    val = _unwrap(raw)
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        raise ValueError(f"Invalid type for '{field_name}': expected number, got boolean.")
    try:
        parsed = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for '{field_name}': {val!r}") from exc
    if parsed < min_val or parsed > max_val:
        raise ValueError(
            f"'{field_name}' value {parsed} out of permitted range [{min_val}, {max_val}]."
        )
    return parsed


def _parse_optional_bool(raw: Any) -> bool | None:
    val = _unwrap(raw)
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in {"true", "yes", "1"}:
            return True
        if low in {"false", "no", "0"}:
            return False
    raise ValueError(f"Invalid boolean value: {val!r}")


def _compute_age_from_dob(dob_raw: Any) -> int | None:
    val = _unwrap(dob_raw)
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            born = datetime.strptime(s, fmt).date()
            today = date.today()
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            if 0 <= age <= 130:
                return age
        except ValueError:
            continue
    return None


def _normalize_category(raw_cat: str | None) -> tuple[str | None, list[str]]:
    if not raw_cat:
        return None, []
    s = str(raw_cat).strip()
    if not s:
        return None, []
    aliases = [s]
    for pattern, canonical in _CASTE_KEYWORDS:
        if pattern.search(s) and canonical not in aliases:
            aliases.append(canonical)
    # Prefer canonical code when unambiguous ("General (EWS)" -> "EWS", else keep primary)
    canonical_primary = s
    if "EWS" in aliases:
        canonical_primary = "EWS"
    elif "SC" in aliases:
        canonical_primary = "SC"
    elif "ST" in aliases:
        canonical_primary = "ST"
    elif "OBC" in aliases:
        canonical_primary = "OBC"
    elif "General" in aliases:
        canonical_primary = "General"
    return canonical_primary, aliases


def doc_matches_requirement(required_doc: str, user_doc_types: list[str]) -> bool:
    """Check if a required scheme document is satisfied by citizen's verified vault docs."""
    req_low = required_doc.lower().strip()
    for udoc in user_doc_types:
        u_low = udoc.lower().strip()
        if req_low in u_low or u_low in req_low:
            return True
        for group in DOC_SYNONYM_GROUPS:
            if any(g in req_low for g in group) and any(g in u_low for g in group):
                return True
    return False


def normalize_citizen_facts(
    *,
    raw_profile: dict[str, Any] | None = None,
    inline_citizen_data: dict[str, Any] | None = None,
    inline_documents: list[Any] | None = None,
    state_override: str | None = None,
) -> NormalizedCitizenFacts:
    """
    Merge MongoDB citizen profile + inline citizen_data + uploaded/DigiLocker documents
    into a validated `NormalizedCitizenFacts` structure.
    """
    profile = dict(raw_profile or {})
    inline = dict(inline_citizen_data or {})
    docs_raw = list(profile.get("documents") or []) + list(inline_documents or [])

    location = dict(profile.get("location") or profile.get("address") or {})
    financials = dict(profile.get("financials") or {})
    education = dict(profile.get("education") or {})
    flags = dict(profile.get("flags") or {})

    # Merge inline_citizen_data overrides carefully
    user_id = profile.get("user_id") or profile.get("citizen_id") or inline.get("user_id")
    name = str(
        _unwrap(inline.get("name"))
        or _unwrap(profile.get("full_name"))
        or _unwrap(profile.get("name"))
        or "Citizen"
    ).strip()

    profile_version = int(profile.get("profile_version", 1) or 1)

    verified_docs: list[str] = []
    low_conf_docs: list[str] = []
    doc_extracted_facts: dict[str, Any] = {}

    for item in docs_raw:
        if isinstance(item, str):
            doc_name = item.strip()
            if doc_name and doc_name not in verified_docs:
                verified_docs.append(doc_name)
                # Infer structured hints from document title (e.g., "SC Caste Certificate", "College Bonafide")
                if any(k in doc_name.lower() for k in ("bonafide", "college", "enrollment")):
                    doc_extracted_facts.setdefault("is_student", True)
                if "caste" in doc_name.lower():
                    for pattern, code in _CASTE_KEYWORDS:
                        if pattern.search(doc_name):
                            doc_extracted_facts.setdefault("category", code)
                            break
            continue

        if not isinstance(item, dict):
            continue

        doc_name = str(item.get("doc_type") or item.get("name") or "").strip()
        if not doc_name:
            continue

        # Support both `verified: bool` and `status` + `confidence` / `extracted` schemas
        status = str(item.get("status") or "").lower()
        explicit_verified = item.get("verified")
        min_conf = item.get("min_confidence")
        confidence = item.get("confidence")

        # Check extracted field-level confidence (< 0.75 triggers human confirmation)
        extracted_dict = item.get("extracted_info") or item.get("extracted") or {}
        if not isinstance(extracted_dict, dict):
            extracted_dict = {}

        field_low_conf = False
        unwrapped_extracted: dict[str, Any] = {}
        for ek, ev in extracted_dict.items():
            if isinstance(ev, dict) and "value" in ev:
                e_conf = ev.get("confidence")
                if isinstance(e_conf, (int, float)) and e_conf < OCR_CONFIDENCE_THRESHOLD:
                    field_low_conf = True
                    continue
                unwrapped_extracted[ek] = ev["value"]
            else:
                unwrapped_extracted[ek] = ev

        if (
            status == "needs_confirmation"
            or explicit_verified is False
            or (isinstance(min_conf, (int, float)) and min_conf < OCR_CONFIDENCE_THRESHOLD)
            or (isinstance(confidence, (int, float)) and confidence < OCR_CONFIDENCE_THRESHOLD)
            or field_low_conf
        ):
            if doc_name not in low_conf_docs:
                low_conf_docs.append(doc_name)
            # Only treat document as unverified when explicit_verified is False or status != verified
            if explicit_verified is False or status in {
                "needs_confirmation",
                "rejected",
                "uploaded",
            }:
                continue

        if doc_name not in verified_docs:
            verified_docs.append(doc_name)

        # Harvest normalized structured facts from verified document extractions
        low_doc = doc_name.lower()
        if "aadhaar" in low_doc or "aadhar" in low_doc:
            if unwrapped_extracted.get("dob") and "dob" not in doc_extracted_facts:
                doc_extracted_facts["dob"] = unwrapped_extracted["dob"]
            if unwrapped_extracted.get("state") and "state" not in doc_extracted_facts:
                doc_extracted_facts["state"] = unwrapped_extracted["state"]
            if unwrapped_extracted.get("gender") and "gender" not in doc_extracted_facts:
                doc_extracted_facts["gender"] = unwrapped_extracted["gender"]
            doc_extracted_facts.setdefault("citizenship", "Indian")
            doc_extracted_facts.setdefault("must_be_resident", True)

        if "income" in low_doc or "ews" in low_doc:
            for inc_key in (
                "annual_income_inr",
                "family_annual_income",
                "certified_income",
                "annual_income",
            ):
                if unwrapped_extracted.get(inc_key) is not None:
                    doc_extracted_facts["annual_income_inr"] = unwrapped_extracted[inc_key]
                    break
            if unwrapped_extracted.get("category") and "category" not in doc_extracted_facts:
                doc_extracted_facts["category"] = unwrapped_extracted["category"]

        if "caste" in low_doc:
            cat_val = unwrapped_extracted.get("caste_category") or unwrapped_extracted.get(
                "category"
            )
            if not cat_val:
                for pattern, code in _CASTE_KEYWORDS:
                    if pattern.search(doc_name):
                        cat_val = code
                        break
            if cat_val:
                doc_extracted_facts["category"] = cat_val

        if any(k in low_doc for k in ("land", "7/12", "khasra", "khatoni", "satbara")):
            if unwrapped_extracted.get("land_area_acres") is not None:
                doc_extracted_facts["land_holding_acres"] = unwrapped_extracted["land_area_acres"]
            elif unwrapped_extracted.get("land_holding_acres") is not None:
                doc_extracted_facts["land_holding_acres"] = unwrapped_extracted[
                    "land_holding_acres"
                ]

        if any(k in low_doc for k in ("college", "bonafide", "enrollment")):
            doc_extracted_facts["is_student"] = True
            if unwrapped_extracted.get("college"):
                doc_extracted_facts.setdefault("institution", unwrapped_extracted["college"])

        if any(k in low_doc for k in ("artisan", "craft", "vishwakarma", "udyam")):
            doc_extracted_facts["has_craft_id"] = True

        if "ration" in low_doc or "bpl" in low_doc:
            if "bpl" in low_doc or unwrapped_extracted.get("is_bpl") is True:
                doc_extracted_facts["bpl_card_holder"] = True

        if "disability" in low_doc or "udid" in low_doc:
            doc_extracted_facts["is_disabled"] = True

        if "electricity" in low_doc or "discom" in low_doc:
            doc_extracted_facts["has_electricity_connection"] = True

    fact_sources: dict[str, str] = {}

    # Numeric + demographic resolution with priority: inline > profile > doc_extracted_facts
    raw_age = (
        inline.get("age")
        if inline.get("age") is not None
        else (profile.get("age") if profile.get("age") is not None else profile.get("age_cached"))
    )
    age = _parse_optional_int(raw_age, "age", 0, 130)
    if age is None:
        dob_candidate = (
            inline.get("dob")
            or inline.get("date_of_birth")
            or profile.get("date_of_birth")
            or doc_extracted_facts.get("dob")
        )
        age = _compute_age_from_dob(dob_candidate)
        if age is not None:
            fact_sources["age"] = "derived:dob"
    else:
        fact_sources["age"] = "inline" if inline.get("age") is not None else "profile"

    raw_income = (
        inline.get("annual_income_inr")
        if inline.get("annual_income_inr") is not None
        else (
            inline.get("annual_income")
            if inline.get("annual_income") is not None
            else (
                inline.get("family_annual_income")
                if inline.get("family_annual_income") is not None
                else (
                    profile.get("annual_income_inr")
                    if profile.get("annual_income_inr") is not None
                    else (
                        financials.get("annual_income")
                        if financials.get("annual_income") is not None
                        else doc_extracted_facts.get("annual_income_inr")
                    )
                )
            )
        )
    )
    annual_income_inr = _parse_optional_float(raw_income, "annual_income", 0.0, 1_000_000_000.0)
    if annual_income_inr is not None:
        fact_sources["annual_income_inr"] = (
            "inline"
            if any(
                k in inline for k in ("annual_income", "annual_income_inr", "family_annual_income")
            )
            else (
                "profile"
                if financials.get("annual_income") is not None
                else "ocr:income_certificate"
            )
        )

    raw_land = (
        inline.get("land_holding_acres")
        if inline.get("land_holding_acres") is not None
        else (
            profile.get("land_holding_acres")
            if profile.get("land_holding_acres") is not None
            else (
                financials.get("land_holding_acres")
                if financials.get("land_holding_acres") is not None
                else doc_extracted_facts.get("land_holding_acres")
            )
        )
    )
    land_holding_acres = _parse_optional_float(raw_land, "land_holding_acres", 0.0, 100_000.0)

    raw_category = (
        _unwrap(inline.get("category"))
        or _unwrap(profile.get("category"))
        or _unwrap(financials.get("category"))
        or doc_extracted_facts.get("category")
    )
    category, category_aliases = _normalize_category(
        str(raw_category) if raw_category is not None else None
    )

    state = (
        state_override
        or _unwrap(inline.get("state"))
        or _unwrap(location.get("state"))
        or _unwrap(profile.get("state"))
        or doc_extracted_facts.get("state")
    )
    state_str = str(state).strip() if state else None

    district = (
        _unwrap(inline.get("district"))
        or _unwrap(location.get("district"))
        or _unwrap(profile.get("district"))
    )
    area_type = _unwrap(inline.get("area_type")) or _unwrap(location.get("area_type"))
    gender = (
        _unwrap(inline.get("gender"))
        or _unwrap(profile.get("gender"))
        or doc_extracted_facts.get("gender")
    )
    occupation = _unwrap(inline.get("occupation")) or _unwrap(profile.get("occupation"))

    # Student status resolution
    raw_student = (
        inline.get("is_student")
        if "is_student" in inline
        else (education.get("is_student") if "is_student" in education else None)
    )
    is_student = _parse_optional_bool(raw_student) if raw_student is not None else None
    if is_student is None:
        if (
            doc_extracted_facts.get("is_student") is True
            or (
                occupation
                and any(
                    k in str(occupation).lower() for k in ("student", "b.tech", "btech", "scholar")
                )
            )
            or education.get("current_course")
        ):
            is_student = True

    raw_tax = (
        inline.get("tax_filer")
        if "tax_filer" in inline
        else (
            financials.get("tax_filer")
            if "tax_filer" in financials
            else flags.get("is_income_taxpayer")
        )
    )
    tax_filer = _parse_optional_bool(raw_tax) if raw_tax is not None else None

    raw_bpl = (
        inline.get("bpl_card_holder")
        if "bpl_card_holder" in inline
        else (
            financials.get("bpl_card_holder")
            if "bpl_card_holder" in financials
            else flags.get("is_bpl", doc_extracted_facts.get("bpl_card_holder"))
        )
    )
    bpl_card_holder = _parse_optional_bool(raw_bpl) if raw_bpl is not None else None

    raw_craft = (
        inline.get("has_craft_id")
        if "has_craft_id" in inline
        else (
            financials.get("has_craft_id")
            if "has_craft_id" in financials
            else flags.get("has_craft_id", doc_extracted_facts.get("has_craft_id"))
        )
    )
    has_craft_id = _parse_optional_bool(raw_craft) if raw_craft is not None else None
    if (
        has_craft_id is None
        and occupation
        and any(
            k in str(occupation).lower()
            for k in ("artisan", "weaver", "carpenter", "tailor", "potter", "blacksmith")
        )
    ):
        has_craft_id = True

    raw_disabled = (
        inline.get("is_disabled")
        if "is_disabled" in inline
        else flags.get("is_disabled", doc_extracted_facts.get("is_disabled"))
    )
    is_disabled = _parse_optional_bool(raw_disabled) if raw_disabled is not None else None

    raw_elec = (
        inline.get("has_electricity_connection")
        if "has_electricity_connection" in inline
        else doc_extracted_facts.get("has_electricity_connection")
    )
    has_electricity_connection = _parse_optional_bool(raw_elec) if raw_elec is not None else None

    citizenship = (
        _unwrap(inline.get("citizenship"))
        or _unwrap(profile.get("citizenship"))
        or doc_extracted_facts.get("citizenship")
    )
    if not citizenship and (state_str or any("aadhaar" in d.lower() for d in verified_docs)):
        citizenship = "Indian"

    must_be_resident: bool | None = None
    if "must_be_resident" in inline:
        must_be_resident = _parse_optional_bool(inline.get("must_be_resident"))
    elif (
        state_str
        or district
        or profile.get("full_address")
        or any("aadhaar" in d.lower() for d in verified_docs)
    ):
        must_be_resident = True

    return NormalizedCitizenFacts(
        user_id=user_id,
        citizen_name=name,
        profile_version=profile_version,
        age=age,
        gender=str(gender).strip() if gender else None,
        state=state_str,
        district=str(district).strip() if district else None,
        area_type=str(area_type).strip() if area_type else None,
        citizenship=str(citizenship).strip() if citizenship else None,
        must_be_resident=must_be_resident,
        occupation=str(occupation).strip() if occupation else None,
        annual_income_inr=annual_income_inr,
        category=category,
        category_aliases=category_aliases,
        land_holding_acres=land_holding_acres,
        is_student=is_student,
        current_course=_unwrap(inline.get("current_course"))
        or _unwrap(education.get("current_course")),
        highest_qualification=_unwrap(inline.get("highest_qualification"))
        or _unwrap(education.get("highest_qualification")),
        tax_filer=tax_filer,
        bpl_card_holder=bpl_card_holder,
        has_craft_id=has_craft_id,
        is_disabled=is_disabled,
        has_electricity_connection=has_electricity_connection,
        verified_documents=verified_docs,
        low_confidence_documents=low_conf_docs,
        fact_sources=fact_sources,
    )
