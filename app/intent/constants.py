"""
Sahayak AI Engine — Discovery & Query Intent Constants.

Branch:
    feature/discovery-query-intent

Responsibility:
    Defines canonical intent enums, guardrail rejection codes, downstream teammate
    target modules, and confidence thresholds in an isolated namespace so teammates
    working on Eligibility, Scraping/Form-Filling, and Document MCPs never face
    merge conflicts.
"""

from __future__ import annotations

from enum import Enum


class IntentType(str, Enum):
    """Canonical citizen query intents for the Sahayak omnibox & assistant."""

    PENDING_SCHEMES_STATUS = "PENDING_SCHEMES_STATUS"
    CHECK_ELIGIBILITY = "CHECK_ELIGIBILITY"
    SCHEME_QNA = "SCHEME_QNA"
    START_APPLICATION = "START_APPLICATION"
    DOCUMENT_VAULT_QUERY = "DOCUMENT_VAULT_QUERY"
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
    GUARDRAIL_BLOCKED = "GUARDRAIL_BLOCKED"


class TargetModule(str, Enum):
    """Downstream module/teammate service that handles the resolved intent."""

    APPLICATION_TRACKER = "APPLICATION_TRACKER"
    ELIGIBILITY_ENGINE = "ELIGIBILITY_ENGINE"
    QNA_RESPONDER = "QNA_RESPONDER"
    FORM_AUTOFILL_ENGINE = "FORM_AUTOFILL_ENGINE"
    DOCUMENT_VAULT = "DOCUMENT_VAULT"
    USER_CLARIFICATION = "USER_CLARIFICATION"
    NONE = "NONE"


class GuardrailCode(str, Enum):
    """Reason code emitted by the 5-layer pre/post-LLM guardrail pipeline."""

    PASSED = "PASSED"
    EMPTY_OR_GIBBERISH = "EMPTY_OR_GIBBERISH"
    QUERY_TOO_LONG = "QUERY_TOO_LONG"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    NOSQL_OR_CODE_INJECTION = "NOSQL_OR_CODE_INJECTION"
    CIVIC_COMPLIANCE_BLOCK = "CIVIC_COMPLIANCE_BLOCK"
    OUT_OF_DOMAIN = "OUT_OF_DOMAIN"


# Map each valid intent to its primary downstream module
INTENT_TO_MODULE: dict[IntentType, TargetModule] = {
    IntentType.PENDING_SCHEMES_STATUS: TargetModule.APPLICATION_TRACKER,
    IntentType.CHECK_ELIGIBILITY: TargetModule.ELIGIBILITY_ENGINE,
    IntentType.SCHEME_QNA: TargetModule.QNA_RESPONDER,
    IntentType.START_APPLICATION: TargetModule.FORM_AUTOFILL_ENGINE,
    IntentType.DOCUMENT_VAULT_QUERY: TargetModule.DOCUMENT_VAULT,
    IntentType.CLARIFICATION_NEEDED: TargetModule.USER_CLARIFICATION,
    IntentType.GUARDRAIL_BLOCKED: TargetModule.NONE,
}

# Confidence & safety thresholds
MIN_INTENT_CONFIDENCE: float = 0.62
MIN_SCHEME_MATCH_SCORE: float = 0.28
MAX_QUERY_LENGTH: int = 1000
MIN_QUERY_LENGTH: int = 2
