"""Tests for deterministic JSON rule-tree evaluator, fact normalizer, and document gap detection."""

from __future__ import annotations

from app.eligibility.engine import DeterministicEligibilityEngine
from app.eligibility.fact_normalizer import normalize_citizen_facts
from app.eligibility.model_config import EligibilityModelAdapter
from app.eligibility.rule_engine import DeterministicRuleEvaluator
from app.eligibility.schemas import RecommendationRequest
from app.integrations.mongodb import DECLARATIVE_SCHEMES, MongoDBManager
from app.schemas.common import EligibilityVerdict


class _InMemoryMongo(MongoDBManager):
    def _connect(self) -> None:
        self.client = None
        self.db = None
        self.using_mock = True


def _offline_engine() -> tuple[DeterministicEligibilityEngine, _InMemoryMongo]:
    mongo = _InMemoryMongo()
    mongo.seed_database()
    adapter = EligibilityModelAdapter(model_id="mock/deterministic-ranker", enabled=False)
    return DeterministicEligibilityEngine(mongo=mongo, model_adapter=adapter), mongo


def test_aarav_missing_bank_passbook_outputs_nsp_97_pct_and_flags_gap() -> None:
    """Example scenario: Aarav has verified student docs EXCEPT Bank Passbook -> #1 NSP 97% match."""
    engine, _ = _offline_engine()
    req = RecommendationRequest(
        citizen_data={
            "name": "Aarav Patel",
            "age": 19,
            "state": "Gujarat",
            "category": "SC",
            "annual_income": 180000,
            "is_student": True,
        },
        documents=[
            "Aadhaar Card",
            "12th Board Marksheet",
            "College Bonafide",
            "SC Caste Certificate",
            "Family Income Certificate",
        ],
        top_k=3,
        use_llm_ranking=False,
    )
    report = engine.recommend(req)

    assert report.total_schemes_analyzed == len(DECLARATIVE_SCHEMES)
    assert len(report.top_recommendations) >= 1
    top1 = report.top_recommendations[0]
    assert top1.scheme_id == "nsp-scholarship"
    assert top1.verdict == EligibilityVerdict.LIKELY_ELIGIBLE
    assert top1.estimated_annual_value_inr == 50000
    assert top1.match_score == 97
    assert top1.missing_documents == ["Bank Passbook"]
    assert "Bank Passbook" in top1.rationale


def test_student_uploads_only_bonafide_and_caste_cert_partial_recommendation() -> None:
    """Student uploads ONLY College Bonafide + SC Caste Certificate with minimal profile."""
    engine, _ = _offline_engine()
    req = RecommendationRequest(
        citizen_data={"name": "Aarav Patel", "state": "Maharashtra"},
        documents=[
            {
                "doc_type": "College Bonafide",
                "verified": True,
                "extracted_info": {"college": "MMCOE Pune"},
            },
            {
                "doc_type": "SC Caste Certificate",
                "verified": True,
                "extracted_info": {"caste_category": "SC"},
            },
        ],
        include_partial_matches=True,
        use_llm_ranking=False,
    )
    report = engine.recommend(req)

    nsp_matches = [r for r in report.all_eligible_schemes if r.scheme_id == "nsp-scholarship"]
    assert len(nsp_matches) == 1
    nsp = nsp_matches[0]
    assert nsp.verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION
    assert "Bank Passbook" in nsp.missing_documents
    assert "Family Income Certificate" in nsp.missing_documents
    assert "annual_income_inr" in nsp.missing_information
    assert "age" in nsp.missing_information
    assert nsp.estimated_annual_value_inr == 50000


def test_seed_profiles_top_benefit_ranking_farmer_and_artisan() -> None:
    """Verify Ramesh (Farmer) & Sunita (Artisan) get deterministic top-benefit rankings."""
    engine, _ = _offline_engine()

    farmer_report = engine.recommend(
        RecommendationRequest(user_id="user_male_farmer", top_k=3, use_llm_ranking=False)
    )
    farmer_ids = [r.scheme_id for r in farmer_report.top_recommendations]
    assert "ayushman-bharat" in farmer_ids
    assert "pm-kisan" in farmer_ids
    # Highest rupee benefit (Ayushman Rs 5L) ranked ahead of PM-Kisan (Rs 6k)
    assert farmer_ids[0] == "ayushman-bharat"
    assert farmer_ids.index("pm-kisan") < farmer_ids.index("nvsp-voter-id")
    # Farmer is NOT a student -> nsp-scholarship MUST be excluded
    assert any(ex.scheme_id == "nsp-scholarship" for ex in farmer_report.excluded_schemes)

    artisan_report = engine.recommend(
        RecommendationRequest(user_id="user_female_artisan", top_k=3, use_llm_ranking=False)
    )
    artisan_ids = [r.scheme_id for r in artisan_report.top_recommendations]
    assert artisan_ids[0] == "pm-vishwakarma"
    assert any(ex.scheme_id == "pm-kisan" for ex in artisan_report.excluded_schemes)


def test_recursive_json_rule_tree_all_any_not_operators() -> None:
    """Verify `all`, `any`, `not`, `nin`, `exists`, `contains` operators in rule trees."""
    evaluator = DeterministicRuleEvaluator()
    scheme = {
        "scheme_id": "custom-complex-scheme",
        "name": "Custom State Youth & Artisan Support",
        "benefit": {"estimated_annual_value_inr": 25000, "summary": "Rs. 25,000 grant"},
        "rules": {
            "all": [
                {"field": "age", "op": "gte", "value": 18},
                {
                    "any": [
                        {"field": "is_student", "op": "eq", "value": True},
                        {"field": "has_craft_id", "op": "eq", "value": True},
                    ]
                },
                {"not": {"field": "tax_filer", "op": "eq", "value": True}},
                {"field": "category", "op": "nin", "value": ["ExcludedCat"]},
                {"field": "state", "op": "exists", "value": True},
                {"field": "occupation", "op": "contains", "value": "Weaver"},
            ]
        },
        "required_documents": [{"doc_type": "Aadhaar Card", "mandatory": True}],
    }

    facts_ok = normalize_citizen_facts(
        inline_citizen_data={
            "age": 24,
            "is_student": False,
            "has_craft_id": True,
            "tax_filer": False,
            "category": "OBC",
            "state": "Maharashtra",
            "occupation": "Handloom Weaver",
        },
        inline_documents=["Aadhaar Card"],
    )
    ev_ok = evaluator.evaluate_scheme(scheme, facts_ok)
    assert ev_ok.verdict == EligibilityVerdict.LIKELY_ELIGIBLE
    assert ev_ok.match_score == 100

    # Tax filer fails the `not` clause
    facts_taxpayer = normalize_citizen_facts(
        inline_citizen_data={
            "age": 24,
            "has_craft_id": True,
            "tax_filer": True,
            "category": "OBC",
            "state": "Maharashtra",
            "occupation": "Handloom Weaver",
        }
    )
    ev_fail = evaluator.evaluate_scheme(scheme, facts_taxpayer)
    assert ev_fail.verdict == EligibilityVerdict.NOT_ELIGIBLE


def test_low_confidence_ocr_documents_not_promoted_as_verified() -> None:
    """Documents with OCR confidence < 0.75 must be flagged and NOT satisfy doc requirements."""
    engine, _ = _offline_engine()
    req = RecommendationRequest(
        citizen_data={
            "age": 19,
            "state": "Gujarat",
            "category": "SC",
            "annual_income": 180000,
            "is_student": True,
        },
        documents=[
            {"doc_type": "Aadhaar Card", "verified": True, "confidence": 0.96},
            {"doc_type": "12th Board Marksheet", "verified": True, "confidence": 0.91},
            {"doc_type": "College Enrollment ID", "verified": True, "confidence": 0.92},
            {"doc_type": "Caste Certificate", "verified": True, "confidence": 0.95},
            {
                "doc_type": "Family Income Certificate",
                "status": "needs_confirmation",
                "verified": False,
                "min_confidence": 0.62,
                "extracted": {"annual_income_inr": {"value": 180000, "confidence": 0.62}},
            },
            {"doc_type": "Bank Passbook", "verified": True, "confidence": 0.90},
        ],
        use_llm_ranking=False,
    )
    report = engine.recommend(req)
    nsp = next(r for r in report.all_eligible_schemes if r.scheme_id == "nsp-scholarship")
    assert "Family Income Certificate" in nsp.low_confidence_documents
    assert "Family Income Certificate" in nsp.missing_documents


def test_schemes_flagged_needs_review_are_skipped() -> None:
    """Schemes with `provenance.needs_review == True` are excluded from recommendations."""
    mongo = _InMemoryMongo()
    mongo.seed_database()
    mongo._in_memory_schemes["pm-surya-ghar"] = {
        **mongo.get_scheme_by_id("pm-surya-ghar"),
        "provenance": {"needs_review": True},
    }
    engine = DeterministicEligibilityEngine(
        mongo=mongo,
        model_adapter=EligibilityModelAdapter(model_id="mock/deterministic-ranker", enabled=False),
    )
    report = engine.recommend(
        RecommendationRequest(user_id="user_male_farmer", use_llm_ranking=False)
    )
    all_ids = [r.scheme_id for r in report.all_eligible_schemes] + [
        e.scheme_id for e in report.excluded_schemes
    ]
    assert "pm-surya-ghar" not in all_ids
