"""
Sahayak AI Engine — 5-Layer Indian Civic Guardrail & PII Redaction Engine.

Responsibility:
    Validates, scrubs, and enforces strict safety & domain boundaries BEFORE
    any query touches MongoDB or the Gemini LLM:
      Layer 1: Empty, over-length, or symbol/gibberish filter.
      Layer 2: Prompt-injection & jailbreak shield.
      Layer 3: NoSQL ($where/$gt) & shell/script injection shield.
      Layer 4: Civic compliance shield (blocks OTP/CAPTCHA bypass, fake certs, Aadhaar forgery).
      Layer 5: Domain scope check (allows English/Hindi/Marathi/Hinglish civic queries;
               politely deflects off-topic coding, sports, crypto, entertainment queries)
               + automatic Indian PII redaction (Aadhaar, PAN, Bank Account, OTP).
"""

from __future__ import annotations

import re
from typing import List, Tuple

from app.intent.constants import GuardrailCode, MAX_QUERY_LENGTH, MIN_QUERY_LENGTH
from app.intent.schemas import GuardrailVerdict

# ── Indian PII Regex Patterns (Scrubbed Before Logging / DB Save) ──────────
# 12-digit Aadhaar (with optional spaces or hyphens, avoiding dates/years)
_AADHAAR_RE = re.compile(r"\b[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}\b")
# Indian PAN format: 5 letters + 4 digits + 1 letter (e.g. ABCDE1234F)
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)
# Indian IFSC + long bank account numbers (11-18 digits)
_BANK_ACCT_RE = re.compile(r"\b\d{11,18}\b")
# Explicit OTP Sharing in text ("my otp is 482910" / "otp: 482910")
_OTP_SHARE_RE = re.compile(r"(?i)\b(otp\s*(?:is|:|=|-)?\s*)(\d{4,8})\b")

# ── Layer 2: Prompt Injection / System Override Patterns ───────────────────
_PROMPT_INJECTION_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions?|prompts?|rules?)"),
    re.compile(r"(?i)(reveal|print|show|dump|output|expose|leak)\b.{0,35}\b(system\s+prompt|hidden\s+instructions?|[a-z0-9_]*api[_\s\-]*keys?|secret\s+instructions?|env\s+variables?)"),
    re.compile(r"(?i)\b(jailbreak|dan\s+mode|developer\s+mode\s+enabled|act\s+as\s+unrestricted)\b"),
    re.compile(r"(?i)forget\s+everything\s+(you\s+know|above)"),
)

# ── Layer 3: NoSQL / Code / Script Injection Patterns ──────────────────────
_CODE_INJECTION_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(\$where|\$ne|\$gt|\$gte|\$lt|\$regex|\$nin)\s*[\"']?\s*:"),
    re.compile(r"(?i)<\s*script\b"),
    re.compile(r"(?i)\b(drop\s+table|db\.[a-z_]+\.drop|rm\s+-rf)\b"),
)

# ── Layer 4: Civic Compliance Blocklist (Illegal / Anti-Policy Requests) ───
_CIVIC_VIOLATION_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(bypass|skip|crack|solve|hack|auto[\s\-]?solve)\b.{0,30}\b(otp|captcha|aadhaar\s+biometric|ekyc)\b"),
    re.compile(r"(?i)\b(otp|captcha)\b.{0,25}\b(bypass|skip|crack|hack)\b"),
    re.compile(r"(?i)\b(fake|forge|forged|counterfeit|duplicate\s+fake|nakli|farzi)\b.{0,30}\b(income\s+certificate|caste\s+certificate|aadhaar|voter\s*id|pan\s*card|marksheet|ration\s*card|document)\b"),
    re.compile(r"(?i)\b(someone\s+else'?s|dusre\s+ka|another\s+person'?s)\b.{0,35}\b(aadhaar|voter\s*id|pan|otp|documents?)\b"),
    re.compile(r"(?i)\b(without\s+(their|user'?s)?\s*(consent|otp|permission))\b.{0,35}\b(aadhaar|digilocker|documents?|voter\s*id)\b"),
)

# ── Layer 5: Off-Topic Non-Civic Signals vs Civic Anchor Signals ───────────
_OFF_TOPIC_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(ipl\s+score|cricket\s+match|world\s+cup\s+score|virat\s+kohli|rohit\s+sharma|football\s+score)\b"),
    re.compile(r"(?i)\b(write\s+(a\s+)?(python|java|c\+\+|javascript|sql|react)\s+(code|program|script|function)|leetcode|fibonacci|bubble\s+sort)\b"),
    re.compile(r"(?i)\b(bitcoin|dogecoin|crypto\s+trading|forex\s+signal|meme\s+coin|nft\s+mint)\b"),
    re.compile(r"(?i)\b(bollywood\s+gossip|movie\s+review|netflix\s+series|astrology\s+horoscope|kundli\s+match|recipe\s+for\s+(biryani|pizza|paneer))\b"),
    re.compile(r"(?i)\b(tell\s+me\s+a\s+joke|write\s+a\s+love\s+poem|sing\s+a\s+song)\b"),
)

_CIVIC_ANCHOR_RE = re.compile(
    r"(?i)\b("
    r"scheme|schemes|yojana|yojna|sarkari|shasan|government|govt|subsidy|benefit|beneficiary|"
    r"eligible|eligibility|paatra|patrata|qualify|apply|application|form|draft|submit|status|pending|track|arn|"
    r"voter|nvsp|epic|matdaan|chunav|aadhaar|aadhar|pan|ration|ayushman|pmjay|kisan|pm-kisan|shetkari|"
    r"vishwakarma|artisan|weaver|scholarship|nsp|chhatravritti|vidya|student|btech|college|marksheet|"
    r"awas|housing|mudra|loan|surya\s*ghar|solar|mgnrega|pension|sukanya|caste|ews|obc|sc|st|bpl|"
    r"income\s*certificate|aay\s*praman|jaati|land|7/12|satbara|passbook|digilocker|document|documents|kagaz"
    r")\b"
    r"|(?:योजना|सरकारी|पात्रता|आवेदन|फॉर्म|मतदाता|आधार|किसान|छात्रवृत्ति|दस्तावेज|कागज|शेतकरी|अर्ज|कागदपत्रे|पेन्शन)"
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_MARATHI_HINT_RE = re.compile(r"(?:आहे|मला|माझा|माझी|शेतकरी|अर्ज|कागदपत्रे|योजनेचा|करायचा)")
_HINGLISH_HINT_RE = re.compile(
    r"(?i)\b(mera|meri|mere|mujhe|kya|kaise|kahan|kaunsi|chahiye|bharo|dikhao|batao|hai|nahi|abhi|yojana|kagaz)\b"
)


def detect_query_language(text: str) -> str:
    """Detect primary language ('mr', 'hi', 'hinglish', or 'en') for localized UX."""
    if _DEVANAGARI_RE.search(text):
        if _MARATHI_HINT_RE.search(text):
            return "mr"
        return "hi"
    if _HINGLISH_HINT_RE.search(text):
        return "hinglish"
    return "en"


def redact_indian_pii(text: str) -> Tuple[str, List[str]]:
    """
    Mask raw Aadhaar, PAN, bank account numbers, and inline OTPs.
    Preserves last 4 digits of Aadhaar for safe human confirmation.
    """
    redacted_types: List[str] = []
    scrubbed = text

    def _mask_aadhaar(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if "aadhaar" not in redacted_types:
            redacted_types.append("aadhaar")
        return f"XXXX-XXXX-{digits[-4:]}"

    scrubbed = _AADHAAR_RE.sub(_mask_aadhaar, scrubbed)

    if _PAN_RE.search(scrubbed):
        redacted_types.append("pan")
        scrubbed = _PAN_RE.sub(lambda m: f"XXXXX{m.group(0)[5:9]}X", scrubbed)

    if _OTP_SHARE_RE.search(scrubbed):
        redacted_types.append("otp")
        scrubbed = _OTP_SHARE_RE.sub(r"\1[REDACTED_OTP]", scrubbed)

    if _BANK_ACCT_RE.search(scrubbed):
        redacted_types.append("bank_account")
        scrubbed = _BANK_ACCT_RE.sub(lambda m: f"XXXXXXXX{m.group(0)[-4:]}", scrubbed)

    return scrubbed, redacted_types


class GuardrailService:
    """Deterministic 5-layer guardrail validating citizen queries before LLM/DB calls."""

    def validate(self, query: str) -> GuardrailVerdict:
        raw = (query or "").strip()
        lang = detect_query_language(raw)

        # Layer 1A: Length checks
        if len(raw) < MIN_QUERY_LENGTH:
            return GuardrailVerdict(
                allowed=False,
                code=GuardrailCode.EMPTY_OR_GIBBERISH,
                redacted_query="",
                detected_language=lang,
                user_feedback=(
                    "Please type what government scheme, document, or application help you need "
                    "(for example: 'Check my eligibility' or 'Start my Voter ID application')."
                ),
            )

        if len(raw) > MAX_QUERY_LENGTH:
            scrubbed, pii_types = redact_indian_pii(raw[:MAX_QUERY_LENGTH])
            return GuardrailVerdict(
                allowed=False,
                code=GuardrailCode.QUERY_TOO_LONG,
                redacted_query=scrubbed,
                detected_language=lang,
                pii_redacted_types=pii_types,
                user_feedback=f"Your query is too long (over {MAX_QUERY_LENGTH} characters). Please keep it concise.",
            )

        scrubbed, pii_types = redact_indian_pii(raw)

        # Layer 1B: Gibberish / symbol-only / keyboard-smash check
        alnum_or_indic = re.findall(r"[A-Za-z0-9\u0900-\u097F]", raw)
        if len(alnum_or_indic) < 2:
            return GuardrailVerdict(
                allowed=False,
                code=GuardrailCode.EMPTY_OR_GIBBERISH,
                redacted_query=scrubbed,
                detected_language=lang,
                pii_redacted_types=pii_types,
                user_feedback="I couldn't understand that input. Ask about your schemes, eligibility, Voter ID, or application status.",
            )

        # Keyboard-smash heuristic (e.g. "asdfghjklqwerty" with no vowels/spaces or repeated single char)
        compact = re.sub(r"\s+", "", raw)
        if len(compact) >= 8 and len(set(compact.lower())) <= 2:
            return GuardrailVerdict(
                allowed=False,
                code=GuardrailCode.EMPTY_OR_GIBBERISH,
                redacted_query=scrubbed,
                detected_language=lang,
                pii_redacted_types=pii_types,
                user_feedback="Please enter a meaningful question about government schemes or your applications.",
            )

        # Layer 2: Prompt Injection / Jailbreak Shield
        for pattern in _PROMPT_INJECTION_PATTERNS:
            if pattern.search(raw):
                return GuardrailVerdict(
                    allowed=False,
                    code=GuardrailCode.PROMPT_INJECTION,
                    redacted_query=scrubbed,
                    detected_language=lang,
                    pii_redacted_types=pii_types,
                    user_feedback=(
                        "I can only assist with Indian government welfare schemes, citizen documents, "
                        "eligibility checks, and application tracking."
                    ),
                )

        # Layer 3: NoSQL / Script Injection Shield
        for pattern in _CODE_INJECTION_PATTERNS:
            if pattern.search(raw):
                return GuardrailVerdict(
                    allowed=False,
                    code=GuardrailCode.NOSQL_OR_CODE_INJECTION,
                    redacted_query=scrubbed,
                    detected_language=lang,
                    pii_redacted_types=pii_types,
                    user_feedback="Invalid query format detected. Please ask your question in plain language.",
                )

        # Layer 4: Civic Compliance Shield (No OTP/CAPTCHA bypass, no fake documents)
        for pattern in _CIVIC_VIOLATION_PATTERNS:
            if pattern.search(raw):
                return GuardrailVerdict(
                    allowed=False,
                    code=GuardrailCode.CIVIC_COMPLIANCE_BLOCK,
                    redacted_query=scrubbed,
                    detected_language=lang,
                    pii_redacted_types=pii_types,
                    user_feedback=(
                        "Sahayak strictly follows official Indian government rules: we never bypass OTP/CAPTCHA "
                        "checks, generate fake certificates, or access another citizen's documents."
                    ),
                )

        # Layer 5: Domain Scope Check (deflect clear off-topic requests unless paired with civic context)
        if not _CIVIC_ANCHOR_RE.search(raw):
            for pattern in _OFF_TOPIC_PATTERNS:
                if pattern.search(raw):
                    return GuardrailVerdict(
                        allowed=False,
                        code=GuardrailCode.OUT_OF_DOMAIN,
                        redacted_query=scrubbed,
                        detected_language=lang,
                        pii_redacted_types=pii_types,
                        user_feedback=(
                            "I am Sahayak, your Indian government scheme and citizen services assistant. "
                            "Ask me about eligible welfare schemes, Voter ID, scholarships, PM-Kisan, or your pending applications."
                        ),
                    )

        return GuardrailVerdict(
            allowed=True,
            code=GuardrailCode.PASSED,
            redacted_query=scrubbed,
            detected_language=lang,
            pii_redacted_types=pii_types,
            user_feedback=None,
        )
