"""
Citizen AI Engine — Document Service.

Layer:
    Core → Services → Document

Responsibility:
    Business logic for document OCR analysis and verification.
"""

from __future__ import annotations

from typing import Any

from app.agents.document.agent import DocumentIntelligenceAgent
from app.observability.logging import get_logger
from app.schemas.common import AgentContext

logger = get_logger(__name__)


class DocumentService:
    """Service for processing document uploads."""

    def __init__(self, document_agent: DocumentIntelligenceAgent) -> None:
        self._agent = document_agent

    async def analyze_document(self, filename: str, content_type: str, document_bytes: bytes) -> dict[str, Any]:
        """Process citizen document upload."""
        context = AgentContext()
        result = await self._agent.execute(
            {"filename": filename, "content_type": content_type, "document_bytes": document_bytes},
            context,
        )
        return result.output_data
