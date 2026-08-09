"""Integration tests for REST AI endpoints."""

from fastapi.testclient import TestClient


def test_chat_endpoint(test_client: TestClient):
    payload = {"message": "I want solar panel subsidy"}
    response = test_client.post("/api/v1/ai/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "session_id" in data
    assert data["status"] == "completed"


def test_scheme_search_endpoint(test_client: TestClient):
    payload = {"query": "solar rooftop housing society"}
    response = test_client.post("/api/v1/schemes/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "schemes" in data
