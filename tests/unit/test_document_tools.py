"""Unit tests for MCP/ADK-compatible DocumentVaultTools."""

from __future__ import annotations

import base64

import pytest

fitz = pytest.importorskip("fitz")

from app.agents.document.agent import DocumentIntelligenceAgent
from app.agents.document.tools import MCP_TOOL_DEFINITIONS, DocumentVaultTools
from app.integrations.minio.client import MinIOClient
from app.integrations.mongodb import MongoDBManager
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.pipeline import DocumentProcessingPipeline
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator
from app.providers.ocr import PaddleOCRProvider
from app.services.document_service import DocumentService


def _make_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.asyncio
async def test_document_vault_tools_lifecycle():
    pipeline = DocumentProcessingPipeline(
        DocumentPreprocessor(),
        OCRExtractor(PaddleOCRProvider(enable_paddle=False)),
        OCRValidator(min_confidence_threshold=0.75),
    )
    service = DocumentService(
        document_agent=DocumentIntelligenceAgent(pipeline),
        minio_client=MinIOClient(use_in_memory_fallback=True),
        mongo_manager=MongoDBManager(uri="mongodb://127.0.0.1:29999", db_name="test_tools"),
    )
    tools = DocumentVaultTools(service)

    assert len(tools.as_adk_tools()) == 8
    assert len(MCP_TOOL_DEFINITIONS) == 8

    pdf_bytes = _make_pdf(
        "DISABILITY CERTIFICATE\n"
        "UDID No: UDID-MH-2026-881\n"
        "Name: Kiran Joshi\n"
        "45% disability\n"
        "Issue Date: 05/01/2026\n"
    )
    upload_res = await tools.upload_document(
        citizen_id="cit-tools-1",
        filename="udid.pdf",
        content_type="application/pdf",
        content_base64=base64.b64encode(pdf_bytes).decode("ascii"),
    )
    doc_id = upload_res["document"]["document_id"]
    assert upload_res["document"]["doc_type"] == "disability_certificate"

    listed = await tools.list_documents("cit-tools-1")
    assert listed["total"] == 1

    meta = await tools.get_document_metadata("cit-tools-1", doc_id)
    assert meta["document_id"] == doc_id

    fetched = await tools.fetch_document("cit-tools-1", doc_id)
    assert base64.b64decode(fetched["content_base64"]) == pdf_bytes

    extracted = await tools.extract_document_data("cit-tools-1", doc_id)
    assert "extraction" in extracted

    confirmed = await tools.confirm_document_data(
        citizen_id="cit-tools-1",
        document_id=doc_id,
        confirmed_fields={"disability_percentage": "45%"},
    )
    assert confirmed["status"] == "confirmed"

    verified = await tools.verify_document("cit-tools-1", doc_id)
    assert verified["is_authenticity_verified"] is False

    details = await tools.get_confirmed_citizen_details("cit-tools-1")
    assert details["confirmed_documents_count"] == 1
    assert details["facts"]["disability_percentage"] == "45%"
