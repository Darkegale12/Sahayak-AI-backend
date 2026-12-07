"""Integration & regression tests for Eligibility & Sahayak FastAPI endpoints and MongoDB cache."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents.eligibility.agent import EligibilityAgent
from app.api.deps import get_eligibility_engine, get_eligibility_service
from app.eligibility.engine import DeterministicEligibilityEngine
from app.eligibility.model_config import EligibilityModelAdapter
from app.integrations.mongodb import MongoDBManager
from app.main import app
from app.services.eligibility_service import EligibilityService


class _InMemoryMongo(MongoDBManager):
    def _connect(self) -> None:
        self.client = None
        self.db = None
        self.using_mock = True


@pytest.fixture
def eligibility_client() -> TestClient:
    mongo = _InMemoryMongo()
    mongo.seed_database()
    adapter = EligibilityModelAdapter(model_id="mock/deterministic-ranker", enabled=False)
    engine = DeterministicEligibilityEngine(mongo=mongo, model_adapter=adapter)
    service = EligibilityService(EligibilityAgent(mongo=mongo), recommendation_engine=engine)

    app.dependency_overrides[get_eligibility_engine] = lambda: engine
    app.dependency_overrides[get_eligibility_service] = lambda: service
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_recommend_endpoint_and_cache_invalidation(eligibility_client: TestClient) -> None:
    """POST /api/v1/eligibility/recommend works E2E and caches by (user_id, profile_version)."""
    res1 = eligibility_client.post(
        "/api/v1/eligibility/recommend",
        json={"user_id": "user_teenage_student", "top_k": 3, "use_llm_ranking": False},
    )
    assert res1.status_code == 200
    d1 = res1.json()
    assert d1["cached"] is False
    assert d1["top_recommendations"][0]["scheme_id"] == "nsp-scholarship"
    assert d1["top_recommendations"][0]["estimated_annual_value_inr"] == 50000

    # Repeat call hits cache
    res2 = eligibility_client.post(
        "/api/v1/eligibility/recommend",
        json={"user_id": "user_teenage_student", "top_k": 2, "use_llm_ranking": False},
    )
    assert res2.status_code == 200
    d2 = res2.json()
    assert d2["cached"] is True
    assert len(d2["top_recommendations"]) == 2

    # History endpoint returns persisted report card
    hist = eligibility_client.get("/api/v1/eligibility/recommendations/user_teenage_student")
    assert hist.status_code == 200
    assert hist.json()["count"] >= 1


def test_recommend_endpoint_inline_student_missing_bank_passbook(
    eligibility_client: TestClient,
) -> None:
    """Inline student facts + docs outputs #1 NSP 97% match & flags Bank Passbook gap."""
    res = eligibility_client.post(
        "/api/v1/eligibility/recommend",
        json={
            "citizen_data": {
                "name": "Aarav Patel",
                "age": 19,
                "state": "Gujarat",
                "category": "SC",
                "annual_income": 180000,
                "is_student": True,
            },
            "documents": [
                "Aadhaar Card",
                "12th Board Marksheet",
                "College Bonafide",
                "SC Caste Certificate",
                "Family Income Certificate",
            ],
            "top_k": 3,
            "use_llm_ranking": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    top1 = data["top_recommendations"][0]
    assert top1["scheme_id"] == "nsp-scholarship"
    assert top1["match_score"] == 97
    assert top1["missing_documents"] == ["Bank Passbook"]


def test_error_status_codes_and_model_info(eligibility_client: TestClient) -> None:
    """Unknown user -> 404; invalid citizen_data -> 422; /model-info exposes safe metadata."""
    res_404 = eligibility_client.post(
        "/api/v1/eligibility/recommend",
        json={"user_id": "unknown_citizen_xyz"},
    )
    assert res_404.status_code == 404

    res_422 = eligibility_client.post(
        "/api/v1/eligibility/recommend",
        json={"citizen_data": {"age": -10}},
    )
    assert res_422.status_code == 422

    info = eligibility_client.get("/api/v1/eligibility/model-info")
    assert info.status_code == 200
    info_json = info.json()
    assert "model_id" in info_json
    assert "api_key" not in info_json


def test_backward_compatible_eligibility_and_sahayak_endpoints(
    eligibility_client: TestClient,
) -> None:
    """Verify existing /eligibility/evaluate and /sahayak/evaluate* routes continue functioning."""
    r1 = eligibility_client.post(
        "/api/v1/eligibility/evaluate",
        json={
            "scheme_id": "nsp-scholarship",
            "citizen_data": {
                "age": 19,
                "annual_income": 180000,
                "category": "SC",
                "is_student": True,
            },
        },
    )
    assert r1.status_code == 200
    assert r1.json()["result"]["verdict"] == "likely_eligible"
    assert r1.json()["result"]["rules_passed"] >= 4

    r2 = eligibility_client.post("/api/v1/sahayak/evaluate/user_teenage_student")
    assert r2.status_code == 200
    assert r2.json()["top_recommended_schemes"][0]["scheme_id"] == "nsp-scholarship"

    r3 = eligibility_client.post(
        "/api/v1/sahayak/evaluate",
        json={"user_id": "user_male_farmer", "top_k": 3, "use_llm_ranking": False},
    )
    assert r3.status_code == 200
    assert r3.json()["top_recommendations"][0]["scheme_id"] == "ayushman-bharat"
