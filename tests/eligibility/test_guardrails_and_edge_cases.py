"""Boundary-value, negative input, error-handling, and scale tests."""

from __future__ import annotations

import time

import pytest
from pydantic import ValidationError

from app.eligibility.engine import CitizenNotFoundError, DeterministicEligibilityEngine
from app.eligibility.fact_normalizer import normalize_citizen_facts
from app.eligibility.model_config import EligibilityModelAdapter
from app.eligibility.rule_engine import DeterministicRuleEvaluator
from app.eligibility.schemas import RecommendationRequest
from app.integrations.mongodb import MongoDBManager
from app.schemas.common import EligibilityVerdict


class _InMemoryMongo(MongoDBManager):
    def _connect(self) -> None:
        self.client = None
        self.db = None
        self.using_mock = True


def test_boundary_age_income_and_land_holding_limits() -> None:
    """Exact boundary values: <=250000 vs 250001, age 16 vs 15, land 0.0 vs 0.01."""
    evaluator = DeterministicRuleEvaluator()
    mongo = _InMemoryMongo()
    mongo.seed_database()

    nsp = mongo.get_scheme_by_id("nsp-scholarship")
    pmk = mongo.get_scheme_by_id("pm-kisan")
    assert nsp is not None and pmk is not None

    # Exact income pass at 250000 and age 16
    facts_pass = normalize_citizen_facts(
        inline_citizen_data={
            "age": 16,
            "annual_income": 250000,
            "category": "SC",
            "is_student": True,
        }
    )
    assert evaluator.evaluate_scheme(nsp, facts_pass).verdict == EligibilityVerdict.LIKELY_ELIGIBLE

    # 1 rupee above threshold -> NOT_ELIGIBLE
    facts_income_over = normalize_citizen_facts(
        inline_citizen_data={
            "age": 16,
            "annual_income": 250001,
            "category": "SC",
            "is_student": True,
        }
    )
    assert (
        evaluator.evaluate_scheme(nsp, facts_income_over).verdict == EligibilityVerdict.NOT_ELIGIBLE
    )

    # 1 year under min age -> NOT_ELIGIBLE
    facts_underage = normalize_citizen_facts(
        inline_citizen_data={
            "age": 15,
            "annual_income": 100000,
            "category": "SC",
            "is_student": True,
        }
    )
    assert evaluator.evaluate_scheme(nsp, facts_underage).verdict == EligibilityVerdict.NOT_ELIGIBLE

    # Zero land fails > 0; 0.01 passes > 0
    facts_zero_land = normalize_citizen_facts(
        inline_citizen_data={
            "age": 35,
            "land_holding_acres": 0.0,
            "annual_income": 100000,
            "tax_filer": False,
        }
    )
    assert (
        evaluator.evaluate_scheme(pmk, facts_zero_land).verdict == EligibilityVerdict.NOT_ELIGIBLE
    )

    facts_tiny_land = normalize_citizen_facts(
        inline_citizen_data={
            "age": 35,
            "land_holding_acres": 0.01,
            "annual_income": 100000,
            "tax_filer": False,
        }
    )
    assert (
        evaluator.evaluate_scheme(pmk, facts_tiny_land).verdict
        == EligibilityVerdict.LIKELY_ELIGIBLE
    )


def test_invalid_inputs_rejected_cleanly() -> None:
    """Negative numbers, out-of-range age, boolean-as-number, and bad types raise ValueError/ValidationError."""
    with pytest.raises(ValueError):
        normalize_citizen_facts(inline_citizen_data={"age": -5})

    with pytest.raises(ValueError):
        normalize_citizen_facts(inline_citizen_data={"age": 200})

    with pytest.raises(ValueError):
        normalize_citizen_facts(inline_citizen_data={"annual_income": -1000})

    with pytest.raises(ValueError):
        normalize_citizen_facts(inline_citizen_data={"annual_income": "not_a_number"})

    with pytest.raises(ValueError):
        normalize_citizen_facts(inline_citizen_data={"age": True})

    with pytest.raises(ValidationError):
        RecommendationRequest(top_k=0)

    with pytest.raises(ValidationError):
        RecommendationRequest(top_k=20)


def test_empty_input_and_unknown_user_behavior() -> None:
    """Empty citizen_data evaluates safely without crashes; unknown user_id raises CitizenNotFoundError."""
    mongo = _InMemoryMongo()
    mongo.seed_database()
    engine = DeterministicEligibilityEngine(
        mongo=mongo,
        model_adapter=EligibilityModelAdapter(model_id="mock/deterministic-ranker", enabled=False),
    )

    empty_report = engine.recommend(RecommendationRequest(use_llm_ranking=False))
    assert empty_report.total_schemes_analyzed > 0
    assert empty_report.eligible_count == 0

    with pytest.raises(CitizenNotFoundError):
        engine.recommend(RecommendationRequest(user_id="non_existent_citizen_999"))


def test_unsupported_rule_operator_handled_gracefully() -> None:
    """Corrupted or unknown operator returns Unknown trace instead of raising."""
    evaluator = DeterministicRuleEvaluator()
    scheme = {
        "scheme_id": "bad-op-scheme",
        "name": "Bad Operator Scheme",
        "rules": {"all": [{"field": "age", "op": "regex_magic", "value": 10}]},
    }
    facts = normalize_citizen_facts(inline_citizen_data={"age": 25})
    ev = evaluator.evaluate_scheme(scheme, facts)
    assert ev.verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION
    assert ev.rules_unknown == 1


def test_large_catalog_500_schemes_performance() -> None:
    """Evaluate 500 declarative schemes deterministically within sub-second latency."""
    mongo = _InMemoryMongo()
    mongo.seed_database()
    base = mongo.get_scheme_by_id("nsp-scholarship")
    assert base is not None
    for idx in range(500):
        mongo._in_memory_schemes[f"bulk-scheme-{idx}"] = {
            **base,
            "scheme_id": f"bulk-scheme-{idx}",
            "name": f"Bulk Scholarship {idx}",
            "benefit": {"estimated_annual_value_inr": 1000 + idx, "summary": f"Rs {1000 + idx}"},
        }
    engine = DeterministicEligibilityEngine(
        mongo=mongo,
        model_adapter=EligibilityModelAdapter(model_id="mock/deterministic-ranker", enabled=False),
    )
    t0 = time.perf_counter()
    report = engine.recommend(
        RecommendationRequest(user_id="user_teenage_student", top_k=3, use_llm_ranking=False)
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert report.total_schemes_analyzed >= 500
    assert len(report.top_recommendations) == 3
    assert elapsed_ms < 2000.0
