"""
Citizen AI Engine — Document Intelligence Endpoints.

Layer:
    Core → API → v1 → Documents

Endpoints:
    POST /api/v1/documents/analyze
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.api.deps import get_document_service
from app.services.document_service import DocumentService

documents_router = APIRouter(prefix="/documents", tags=["Document Intelligence"])


@documents_router.post("/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    service: DocumentService = Depends(get_document_service),
) -> dict:
    """Upload citizen document (Aadhaar, PAN, Income Cert) for OCR processing."""
    content = await file.read()
    filename = file.filename or "uploaded_doc.pdf"
    content_type = file.content_type or "application/pdf"

    return await service.analyze_document(filename, content_type, content)
