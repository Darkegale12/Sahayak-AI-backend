"""
Citizen AI Engine — Pytest Shared Fixtures & Setup.

Layer:
    Tests → Conftest
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.providers.mock import MockEmbeddingProvider, MockLLMProvider, MockOCRProvider


@pytest.fixture
def test_client() -> TestClient:
    """FastAPI TestClient instance."""
    return TestClient(app)


@pytest.fixture
def mock_llm() -> MockLLMProvider:
    """Mock LLM provider fixture."""
    return MockLLMProvider()


@pytest.fixture
def mock_embedding() -> MockEmbeddingProvider:
    """Mock embedding provider fixture."""
    return MockEmbeddingProvider()


@pytest.fixture
def mock_ocr() -> MockOCRProvider:
    """Mock OCR provider fixture."""
    return MockOCRProvider()
