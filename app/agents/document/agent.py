"""
Sahayak AI Engine — Document Intelligence Agent.

Layer:
    Core → Agents → Document

Responsibility:
    Coordinates document classification, OCR extraction, field normalization,
    confidence evaluation, and cross-document consistency checking. Flags
    low-confidence or incomplete extractions for citizen confirmation.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.ocr.pipeline import DocumentProcessingPipeline
from app.schemas.common import (
    AgentContext,
    AgentName,
    AgentResult,
    HumanInterventionType,
    TaskStatus,
)
from app.schemas.documents import DocumentType

logger = get_logger(__name__)


class DocumentIntelligenceAgent(BaseAgent):
    """Agent responsible for OCR extraction, classification, and field validation."""

    def __init__(self, ocr_pipeline: DocumentProcessingPipeline) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.DOCUMENT,
                description="Document Intelligence Agent",
                system_instruction="Analyze, classify, and validate uploaded citizen documents.",
            )
        )
        self._pipeline = ocr_pipeline

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        filename = task_input.get("filename", "document.pdf")
        content_type = task_input.get("content_type", "application/pdf")
        doc_bytes = task_input.get("document_bytes", b"")
        expected_type_raw = task_input.get("expected_type")
        expected_type = (
            DocumentType(expected_type_raw)
            if isinstance(expected_type_raw, str)
            else expected_type_raw
        )
        existing_documents = task_input.get("existing_documents", [])
        document_id = task_input.get("document_id", "pending")

        logger.info("document_agent_execution_started", filename=filename, document_id=document_id)

        processed = await self._pipeline.process_document(
            doc_bytes,
            filename,
            content_type,
            expected_type=expected_type,
            existing_documents=existing_documents,
            document_id=document_id,
        )

        needs_confirm = bool(processed.get("needs_user_confirmation", False))
        status = TaskStatus.REQUIRES_USER_ACTION if needs_confirm else TaskStatus.COMPLETED
        intervention = HumanInterventionType.REQUIRES_USER_CONFIRMATION if needs_confirm else None

        return AgentResult(
            task_id=task_input.get("task_id", "task-doc-1"),
            agent=AgentName.DOCUMENT,
            status=status,
            output_data=processed,
            confidence=processed.get("overall_confidence"),
            requires_intervention=intervention,
            intervention_message=(
                "Uncertain or missing document fields detected; please confirm extracted data."
                if needs_confirm
                else None
            ),
            explanation=(
                f"Processed {filename} as {processed.get('document_type')} "
                f"with confidence {processed.get('overall_confidence')}."
            ),
        )
