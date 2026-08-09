"""
Citizen AI Engine — Government Service Integration Interfaces.

Layer:
    Core → Integrations → Government

Responsibility:
    Abstract integration adapters for DigiLocker, API Setu, and official
    government portals.

IMPORTANT ARCHITECTURAL NOTE:
    These are interfaces/adapters for official API integrations.
    This repository DOES NOT fake government access nor attempt to
    bypass CAPTCHA/OTP or government security mechanisms.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class GovernmentDocumentProvider(ABC):
    """Interface for fetching verified citizen documents from government portals (e.g. DigiLocker)."""

    @abstractmethod
    async def fetch_document(self, document_type: str, citizen_id: str, auth_token: str) -> bytes | None:
        """Fetch document binary from government API with citizen consent token."""
        ...


class GovernmentSchemeProvider(ABC):
    """Interface for syncing scheme information directly from official APIs (e.g. API Setu)."""

    @abstractmethod
    async def sync_schemes(self) -> list[dict[str, Any]]:
        """Sync authoritative scheme definitions."""
        ...


class GovernmentApplicationProvider(ABC):
    """Interface for submitting verified applications directly to government endpoints."""

    @abstractmethod
    async def submit_application_draft(self, scheme_id: str, application_data: dict[str, Any]) -> dict[str, Any]:
        """Submit application draft to official portal API where available."""
        ...
