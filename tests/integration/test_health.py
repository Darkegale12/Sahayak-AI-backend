"""Integration tests for FastAPI health endpoints."""

from fastapi.testclient import TestClient


def test_health_endpoint(test_client: TestClient):
    response = test_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_liveness_endpoint(test_client: TestClient):
    response = test_client.get("/liveness")
    assert response.status_code == 200


def test_readiness_endpoint(test_client: TestClient):
    response = test_client.get("/readiness")
    assert response.status_code == 200
