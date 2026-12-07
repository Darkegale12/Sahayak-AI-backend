"""
Sahayak AI Engine — Pydantic Schemas for Deterministic Eligibility & Top-Benefit Recommendations.

Guarantees:
    - Hard eligibility verdicts are computed deterministically by the JSON rule-tree engine.
    - Gemini ranks and explains ONLY eligible/partial schemes passed to it and cannot
      alter rupee values, verdicts, match percentages, or missing-document facts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import EligibilityVerdict


class RecommendationRequest(BaseModel):
    """Input payload for top-benefit scheme eligibility evaluation & ranking."""

    user_id: str | None = Field(
        default=None,
        description="Optional MongoDB citizen user_id; if omitted, uses inline citizen_data + documents.",
    )
    citizen_data: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional inline profile facts (age, annual_income, category, state, is_student, land_holding_acres).",
    )
    documents: list[Any] = Field(
        default_factory=list,
        description="Optional inline documents (doc type strings or dicts with doc_type, verified, extracted_info/extracted, confidence).",
    )
    state_filter: str | None = Field(
        default=None,
        description="Optional state filter override (Central / All India schemes always included).",
    )
    category_filter: str | None = Field(
        default=None,
        description="Optional scheme category filter (e.g., 'Education', 'Agriculture').",
    )
    top_k: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Number of top high-benefit schemes to return in `top_recommendations` (default 3).",
    )
    include_partial_matches: bool = Field(
        default=True,
        description="Include schemes with `INSUFFICIENT_INFORMATION` when core criteria match and no rule failed.",
    )
    use_llm_ranking: bool = Field(
        default=True,
        description="Enable Gemini / configured LLM ranking & plain-language rationale over deterministic candidates.",
    )
    bypass_cache: bool = Field(
        default=False,
        description="Force fresh re-evaluation instead of returning cached MongoDB report card.",
    )
    preferred_language: Literal["en", "hi", "mr"] = Field(
        default="en",
        description="Preferred language for plain-language rationale.",
    )

    @field_validator("user_id", "state_filter", "category_filter", mode="before")
    @classmethod
    def _strip_optional_str(cls, val: Any) -> str | None:
        if val is None:
            return None
        s = str(val).strip()
        return s if s else None


class RuleEvaluationTrace(BaseModel):
    """Trace of a single deterministic leaf predicate evaluation."""

    rule_id: str
    field: str
    operator: str
    expected: Any
    actual: Any = None
    passed: bool | None = Field(
        default=None,
        description="True=passed, False=failed, None=missing/unknown citizen fact.",
    )
    reason: str


class RankedSchemeRecommendation(BaseModel):
    """Single recommended scheme in the ranked top-benefit output."""

    rank: int = Field(ge=1)
    scheme_id: str
    scheme_name: str
    short_name: str = ""
    category: str = ""
    department: str = ""
    verdict: EligibilityVerdict
    match_score: int = Field(
        ge=0, le=100, description="Deterministic eligibility & doc readiness %."
    )
    priority: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    estimated_annual_value_inr: int = Field(
        default=0,
        ge=0,
        description="Estimated annual rupee benefit used for top-value prioritization.",
    )
    benefit_summary: str = ""
    rationale: str = Field(
        default="",
        description="Plain-language explanation grounded in satisfied criteria & benefit value.",
    )
    matched_criteria: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(
        default_factory=list,
        description="Citizen profile fields needed to finish deterministic rule evaluation.",
    )
    missing_documents: list[str] = Field(
        default_factory=list,
        description="Required documents absent or unverified in citizen's vault.",
    )
    low_confidence_documents: list[str] = Field(
        default_factory=list,
        description="Documents with OCR confidence < 0.75 awaiting 1-tap user confirmation.",
    )
    required_documents: list[str] = Field(default_factory=list)
    rule_trace: list[RuleEvaluationTrace] = Field(default_factory=list)
    source_url: str | None = None


class ExcludedSchemeItem(BaseModel):
    """Scheme disqualified by one or more hard deterministic rules."""

    scheme_id: str
    scheme_name: str
    reason: str
    failed_rules: list[RuleEvaluationTrace] = Field(default_factory=list)


class RecommendationReportCard(BaseModel):
    """
    Complete deterministic eligibility + top-benefit recommendation report card.
    Persisted in MongoDB `recommendations` collection keyed by `(user_id, profile_version)`.
    """

    recommendation_id: str
    user_id: str | None = None
    citizen_name: str = "Citizen"
    profile_version: int = 1
    generated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    total_schemes_analyzed: int = 0
    eligible_count: int = 0
    partial_match_count: int = 0
    top_recommendations: list[RankedSchemeRecommendation] = Field(default_factory=list)
    all_eligible_schemes: list[RankedSchemeRecommendation] = Field(default_factory=list)
    excluded_schemes: list[ExcludedSchemeItem] = Field(default_factory=list)
    concise_summary: str = ""
    model_used: str = "deterministic_rule_engine"
    ranking_engine: Literal["gemini_ranker", "ollama_ranker", "deterministic_fallback"] = (
        "deterministic_fallback"
    )
    fallback_reason: str | None = None
    cached: bool = False
    processing_time_ms: float = 0.0


class LLMSchemeRankEntry(BaseModel):
    """Single item in Gemini's structured JSON ranking output."""

    scheme_id: str = Field(..., description="Exact scheme_id from the candidate_schemes allowlist.")
    rationale: str = Field(
        ...,
        description="Plain-language 1-2 sentence explanation citing verified criteria, rupee value, and any missing document.",
    )


class LLMRankingOutput(BaseModel):
    """Strict schema enforced on LLM ranking & rationale generation."""

    ranked_schemes: list[LLMSchemeRankEntry] = Field(default_factory=list)
    overall_summary: str = Field(
        default="",
        description="Concise 1-2 sentence summary highlighting the highest-value eligible schemes and immediate next doc upload.",
    )
