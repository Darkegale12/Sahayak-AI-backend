"""
Citizen AI Engine — Document Intelligence Agent.

Layer:
    Core → Agents → Document

Responsibility:
    Coordinates document classification, OCR extraction, field normalization, and
    confidence evaluation. Flags low confidence extractions for user confirmation.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.ocr.pipeline import DocumentProcessingPipeline
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)


class DocumentIntelligenceAgent(BaseAgent):
    """Agent responsible for OCR extraction and document field validation."""

    def __init__(self, ocr_pipeline: DocumentProcessingPipeline) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.DOCUMENT,
                description="Document Intelligence Agent",
                system_instruction="Analyze and validate uploaded citizen documents.",
            )
        )
        self._pipeline = ocr_pipeline

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        filename = task_input.get("filename", "document.pdf")
        content_type = task_input.get("content_type", "application/pdf")
        doc_bytes = task_input.get("document_bytes", b"")

        logger.info("document_agent_execution_started", filename=filename)

        processed = await self._pipeline.process_document(doc_bytes, filename, content_type)

        return AgentResult(
            task_id=task_input.get("task_id", "task-doc-1"),
            agent=AgentName.DOCUMENT,
            status=TaskStatus.COMPLETED,
            output_data=processed,
            confidence=processed.get("overall_confidence"),
            explanation=f"Processed {filename} with confidence {processed.get('overall_confidence')}.",
        )
