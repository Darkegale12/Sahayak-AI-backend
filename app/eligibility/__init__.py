"""
Sahayak AI Engine — Deterministic Eligibility & Top-Benefit Recommendation Package.
"""

from app.eligibility.engine import CitizenNotFoundError, DeterministicEligibilityEngine
from app.eligibility.fact_normalizer import (
    OCR_CONFIDENCE_THRESHOLD,
    NormalizedCitizenFacts,
    normalize_citizen_facts,
)
from app.eligibility.model_config import (
    ELIGIBILITY_MODEL_ID,
    EligibilityModelAdapter,
    ModelCapabilityError,
)
from app.eligibility.ranker import TopBenefitRanker
from app.eligibility.rule_engine import DeterministicRuleEvaluator, SchemeRuleEvaluation
from app.eligibility.schemas import (
    ExcludedSchemeItem,
    LLMRankingOutput,
    RankedSchemeRecommendation,
    RecommendationReportCard,
    RecommendationRequest,
    RuleEvaluationTrace,
)

__all__ = [
    "ELIGIBILITY_MODEL_ID",
    "OCR_CONFIDENCE_THRESHOLD",
    "CitizenNotFoundError",
    "DeterministicEligibilityEngine",
    "DeterministicRuleEvaluator",
    "EligibilityModelAdapter",
    "ExcludedSchemeItem",
    "LLMRankingOutput",
    "ModelCapabilityError",
    "NormalizedCitizenFacts",
    "RankedSchemeRecommendation",
    "RecommendationReportCard",
    "RecommendationRequest",
    "RuleEvaluationTrace",
    "SchemeRuleEvaluation",
    "TopBenefitRanker",
    "normalize_citizen_facts",
]
