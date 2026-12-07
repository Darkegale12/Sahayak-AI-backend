"""
Sahayak AI Engine — Reusable Agent & MCP-Compatible Document Tool Interfaces.

Layer:
    Core → Agents → Document → Tools

Responsibility:
    Exposes typed async tool functions backed directly by `DocumentService` so
    Sahayak AI agents (and optional MCP adapters) can upload, fetch, list,
    inspect, extract, confirm, verify, and aggregate confirmed citizen documents
    without duplicating business logic or running an unnecessary MCP server.
"""

from __future__ import annotations

import base64
from typing import Any

from app.schemas.documents import DocumentStatus, DocumentType
from app.services.document_service import DocumentService


class DocumentVaultTools:
    """MCP-compatible and ADK-compatible tool interface bound to a DocumentService."""

    def __init__(self, service: DocumentService) -> None:
        self._service = service

    async def upload_document(
        self,
        citizen_id: str,
        filename: str,
        content_type: str,
        content_base64: str,
        expected_type: str | None = None,
    ) -> dict[str, Any]:
        """Upload a base64-encoded PDF/image document into the citizen's secure vault."""
        raw_bytes = base64.b64decode(content_base64)
        exp_enum = DocumentType(expected_type) if expected_type else None
        meta, reused = await self._service.upload_document(
            citizen_id=citizen_id,
            filename=filename,
            content_type=content_type,
            document_bytes=raw_bytes,
            expected_type=exp_enum,
        )
        return {"reused": reused, "document": meta.model_dump(mode="json")}

    async def fetch_document(self, citizen_id: str, document_id: str) -> dict[str, Any]:
        """Fetch an owned document's metadata and integrity-checked bytes (base64)."""
        meta, data = await self._service.fetch_document_content(document_id, citizen_id)
        return {
            "document_id": meta.document_id,
            "filename": meta.original_filename,
            "mime_type": meta.storage.mime_type if meta.storage else "application/octet-stream",
            "size_bytes": len(data),
            "content_base64": base64.b64encode(data).decode("ascii"),
        }

    async def list_documents(
        self,
        citizen_id: str,
        doc_type: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """List all documents in a citizen's vault."""
        dt = DocumentType(doc_type) if doc_type else None
        st = DocumentStatus(status) if status else None
        docs = self._service.list_documents(citizen_id=citizen_id, doc_type=dt, status=st)
        return {
            "citizen_id": citizen_id,
            "total": len(docs),
            "documents": [d.model_dump(mode="json") for d in docs],
        }

    async def get_document_metadata(self, citizen_id: str, document_id: str) -> dict[str, Any]:
        """Get metadata and extracted fields for a citizen-owned document."""
        meta = self._service.get_document_metadata(document_id=document_id, citizen_id=citizen_id)
        return meta.model_dump(mode="json")

    async def extract_document_data(
        self,
        citizen_id: str,
        document_id: str,
        expected_type: str | None = None,
    ) -> dict[str, Any]:
        """Run OCR extraction and cross-document checks on a stored document."""
        exp_enum = DocumentType(expected_type) if expected_type else None
        meta, extraction = await self._service.extract_document_data(
            document_id=document_id,
            citizen_id=citizen_id,
            expected_type=exp_enum,
        )
        return {
            "document": meta.model_dump(mode="json"),
            "extraction": extraction.model_dump(mode="json", exclude={"raw_text"}),
        }

    async def confirm_document_data(
        self,
        citizen_id: str,
        document_id: str,
        confirmed_fields: dict[str, Any],
        accept_extracted_defaults: bool = True,
        doc_type: str | None = None,
    ) -> dict[str, Any]:
        """Confirm or correct extracted fields for a citizen's document."""
        dt = DocumentType(doc_type) if doc_type else None
        meta = self._service.confirm_document_data(
            document_id=document_id,
            citizen_id=citizen_id,
            confirmed_fields=confirmed_fields,
            accept_extracted_defaults=accept_extracted_defaults,
            doc_type=dt,
        )
        return meta.model_dump(mode="json")

    async def verify_document(self, citizen_id: str, document_id: str) -> dict[str, Any]:
        """Inspect provenance and verification status without treating OCR as government proof."""
        return self._service.verify_document_status(document_id=document_id, citizen_id=citizen_id)

    async def get_confirmed_citizen_details(self, citizen_id: str) -> dict[str, Any]:
        """Aggregate confirmed citizen facts across the vault for scheme eligibility & auto-fill."""
        summary = self._service.get_confirmed_citizen_details(citizen_id=citizen_id)
        return summary.model_dump(mode="json")

    def as_adk_tools(self) -> list[Any]:
        """Return bound callables ready for BaseAgent.register_tool()."""
        return [
            self.upload_document,
            self.fetch_document,
            self.list_documents,
            self.get_document_metadata,
            self.extract_document_data,
            self.confirm_document_data,
            self.verify_document,
            self.get_confirmed_citizen_details,
        ]


MCP_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "upload_document",
        "description": "Upload and validate a PDF/JPEG/PNG document into the citizen's secure MinIO vault.",
        "required": ["citizen_id", "filename", "content_type", "content_base64"],
    },
    {
        "name": "fetch_document",
        "description": "Fetch an owned document binary from MinIO after ownership and SHA-256 verification.",
        "required": ["citizen_id", "document_id"],
    },
    {
        "name": "list_documents",
        "description": "List documents belonging to the authenticated citizen.",
        "required": ["citizen_id"],
    },
    {
        "name": "get_document_metadata",
        "description": "Retrieve metadata, confidence scores, and extracted fields for a citizen document.",
        "required": ["citizen_id", "document_id"],
    },
    {
        "name": "extract_document_data",
        "description": "Run OCR extraction, field confidence scoring, and cross-document checks.",
        "required": ["citizen_id", "document_id"],
    },
    {
        "name": "confirm_document_data",
        "description": "Store citizen-confirmed values for uncertain or missing OCR fields.",
        "required": ["citizen_id", "document_id", "confirmed_fields"],
    },
    {
        "name": "verify_document",
        "description": "Check provenance and authenticity status (distinguishing OCR vs DigiLocker).",
        "required": ["citizen_id", "document_id"],
    },
    {
        "name": "get_confirmed_citizen_details",
        "description": "Aggregate confirmed facts across all citizen documents for eligibility & auto-fill.",
        "required": ["citizen_id"],
    },
]
