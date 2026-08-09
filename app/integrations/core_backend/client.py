"""
Citizen AI Engine — Core Business Backend Client.

Layer:
    Core → Integrations → Core Backend

Responsibility:
    HTTP client for calling the Spring Boot enterprise core backend.
    Enforces service-to-service API key authentication and handles
    citizen profile lookups, scheme persistence, and official
    application submission requests.

Communicates with:
    - Main Java/Spring Boot Enterprise Backend
"""

from __future__ import annotations

from typing import Any

import httpx

from app.observability.logging import get_logger

logger = get_logger(__name__)


class CoreBackendClient:
    """Async HTTP client for Spring Boot core backend communication."""

    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._client: httpx.AsyncClient | None = None

    async def connect(self) -> None:
        """Initialize HTTP client."""
        headers = {
            "X-API-Key": self._api_key,
            "User-Agent": "Citizen-AI-Engine/0.1.0",
            "Content-Type": "application/json",
        }
        self._client = httpx.AsyncClient(base_url=self._base_url, headers=headers, timeout=10.0)
        logger.info("core_backend_client_initialized", base_url=self._base_url)

    async def disconnect(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("core_backend_client_closed")

    async def get_citizen_profile(self, user_id: str) -> dict[str, Any] | None:
        """Fetch citizen profile from Spring Boot core backend."""
        if not self._client:
            logger.warning("core_backend_client_not_initialized")
            return None
        try:
            response = await self._client.get(f"/api/v1/citizens/{user_id}/profile")
            if response.status_code == 200:
                return response.json()
            logger.warning("core_backend_get_profile_failed", status=response.status_code, user_id=user_id)
            return None
        except Exception as e:
            logger.error("core_backend_get_profile_error", user_id=user_id, error=str(e))
            return None

    async def submit_application(self, application_payload: dict[str, Any]) -> dict[str, Any] | None:
        """Hand over verified application payload to Java core backend for submission."""
        if not self._client:
            logger.warning("core_backend_client_not_initialized")
            return None
        try:
            response = await self._client.post("/api/v1/applications/submit", json=application_payload)
            if response.status_code in (200, 201):
                return response.json()
            logger.warning("core_backend_submit_failed", status=response.status_code)
            return None
        except Exception as e:
            logger.error("core_backend_submit_error", error=str(e))
            return None
