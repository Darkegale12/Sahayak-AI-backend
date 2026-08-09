"""End-to-end multi-agent workflow test."""

from fastapi.testclient import TestClient


def test_full_citizen_journey_e2e(test_client: TestClient):
    # 1. Chat intent discovery
    chat_res = test_client.post("/api/v1/ai/chat", json={"message": "I need housing scheme for low income"})
    assert chat_res.status_code == 200
    session_id = chat_res.json()["session_id"]

    # 2. Scheme search
    scheme_res = test_client.post("/api/v1/schemes/search", json={"query": "housing low income"})
    assert scheme_res.status_code == 200

    # 3. Eligibility evaluation
    elig_res = test_client.post(
        "/api/v1/eligibility/evaluate",
        json={"scheme_id": "SCHEME-SURYA-01", "citizen_data": {"annual_income": 180000}},
    )
    assert elig_res.status_code == 200
    assert elig_res.json()["result"]["verdict"] == "likely_eligible"
