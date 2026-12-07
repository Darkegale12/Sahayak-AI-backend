"""
Sahayak AI Engine — Document Vault & Intelligence Endpoints.

Layer:
    Core → API → v1 → Documents

Endpoints:
    POST   /api/v1/documents/analyze            Stateless OCR preview (backward compatible)
    POST   /api/v1/documents/upload             Upload & classify document into MinIO + MongoDB
    GET    /api/v1/documents                    List authenticated citizen's documents
    GET    /api/v1/documents/confirmed-details  Fetch aggregated confirmed citizen facts
    GET    /api/v1/documents/{document_id}      Get document metadata & extracted fields
    GET    /api/v1/documents/{document_id}/download  Securely download original file bytes
    POST   /api/v1/documents/{document_id}/extract   Run/re-run OCR extraction & checks
    POST   /api/v1/documents/{document_id}/confirm   Confirm or correct extracted fields
    GET    /api/v1/documents/{document_id}/verify    Check provenance & authenticity status
    DELETE /api/v1/documents/{document_id}      Authorized deletion from MinIO + MongoDB
"""

from __future__ import annotations

from typing import Any, NoReturn

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile

from app.api.deps import get_current_citizen_id, get_document_service
from app.config import get_settings
from app.schemas.documents import (
    ConfirmedCitizenDetailsResponse,
    DocumentConfirmRequest,
    DocumentConfirmResponse,
    DocumentDeleteResponse,
    DocumentExtractResponse,
    DocumentListResponse,
    DocumentMetadata,
    DocumentStatus,
    DocumentType,
    DocumentUploadResponse,
)
from app.services.document_service import DocumentService, DocumentVaultError

documents_router = APIRouter(prefix="/documents", tags=["Document Intelligence & Vault"])


def _raise_http(exc: DocumentVaultError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


async def _read_bounded_upload(file: UploadFile) -> bytes:
    """Read upload bytes up to max_upload_size_bytes + 1 to prevent memory exhaustion."""
    max_bytes = get_settings().document_vault.max_upload_size_bytes
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
        )
    return content


@documents_router.post("/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    service: DocumentService = Depends(get_document_service),
) -> dict[str, Any]:
    """Upload citizen document (PDF/JPEG/PNG) for stateless OCR preview."""
    content = await _read_bounded_upload(file)
    filename = file.filename or "uploaded_doc.pdf"
    content_type = file.content_type or "application/pdf"
    try:
        return await service.analyze_document(filename, content_type, content)
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    expected_type: DocumentType | None = Form(default=None),
    run_ocr: bool = Form(default=True),
    reuse_existing: bool = Form(default=True),
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentUploadResponse:
    """Validate, deduplicate/reuse, store in MinIO, and run OCR on a citizen document."""
    content = await _read_bounded_upload(file)
    filename = file.filename or "uploaded_doc.pdf"
    content_type = file.content_type or "application/octet-stream"
    try:
        meta, reused = await service.upload_document(
            citizen_id=citizen_id,
            filename=filename,
            content_type=content_type,
            document_bytes=content,
            expected_type=expected_type,
            run_ocr=run_ocr,
            reuse_existing=reuse_existing,
        )
        msg = (
            f"Reused previously uploaded document '{meta.document_id}'."
            if reused
            else f"Document '{meta.document_id}' uploaded securely to vault."
        )
        return DocumentUploadResponse(document=meta, reused=reused, message=msg)
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.get("", response_model=DocumentListResponse)
async def list_documents(
    doc_type: DocumentType | None = Query(default=None),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentListResponse:
    """List documents belonging to the authenticated citizen."""
    docs = service.list_documents(
        citizen_id=citizen_id,
        doc_type=doc_type,
        status=status_filter,
    )
    return DocumentListResponse(citizen_id=citizen_id, total=len(docs), documents=docs)


@documents_router.get("/confirmed-details", response_model=ConfirmedCitizenDetailsResponse)
async def get_confirmed_citizen_details(
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> ConfirmedCitizenDetailsResponse:
    """Return aggregated confirmed citizen facts across the document vault."""
    return service.get_confirmed_citizen_details(citizen_id)


@documents_router.get("/{document_id}", response_model=DocumentMetadata)
async def get_document_metadata(
    document_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentMetadata:
    """Get metadata and extracted/confirmed fields for a single owned document."""
    try:
        return service.get_document_metadata(document_id, citizen_id)
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.get("/{document_id}/download")
async def download_document(
    document_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> Response:
    """Stream original document bytes securely after ownership & integrity verification."""
    try:
        meta, data = await service.fetch_document_content(document_id, citizen_id)
        media_type = meta.storage.mime_type if meta.storage else "application/octet-stream"
        return Response(
            content=data,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{meta.original_filename}"',
                "Cache-Control": "no-store",
            },
        )
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.post("/{document_id}/extract", response_model=DocumentExtractResponse)
async def extract_document_data(
    document_id: str,
    expected_type: DocumentType | None = Query(default=None),
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentExtractResponse:
    """Run or re-run OCR extraction and cross-document checks on a vault document."""
    try:
        meta, extraction = await service.extract_document_data(
            document_id=document_id,
            citizen_id=citizen_id,
            expected_type=expected_type,
        )
        extraction_safe = extraction.model_copy(update={"raw_text": None})
        return DocumentExtractResponse(document=meta, extraction=extraction_safe)
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.post("/{document_id}/confirm", response_model=DocumentConfirmResponse)
async def confirm_document_data(
    document_id: str,
    payload: DocumentConfirmRequest,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentConfirmResponse:
    """Confirm or correct uncertain extracted document information."""
    try:
        meta = service.confirm_document_data(
            document_id=document_id,
            citizen_id=citizen_id,
            confirmed_fields=payload.confirmed_fields,
            accept_extracted_defaults=payload.accept_extracted_defaults,
            doc_type=payload.doc_type,
        )
        return DocumentConfirmResponse(
            document=meta,
            confirmed_fields=meta.confirmed_fields,
            consistency_issues=meta.consistency_issues,
            message="Extracted document information confirmed and saved.",
        )
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.get("/{document_id}/verify")
async def verify_document_provenance(
    document_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> dict[str, Any]:
    """Return provenance and verification state (OCR never counts as issuer proof)."""
    try:
        return service.verify_document_status(document_id, citizen_id)
    except DocumentVaultError as exc:
        _raise_http(exc)


@documents_router.delete("/{document_id}", response_model=DocumentDeleteResponse)
async def delete_document(
    document_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentDeleteResponse:
    """Delete a citizen document from MinIO object storage and MongoDB metadata."""
    try:
        deleted, storage_deleted = await service.delete_document(document_id, citizen_id)
        return DocumentDeleteResponse(
            document_id=document_id,
            deleted=deleted,
            storage_deleted=storage_deleted,
            message="Document deleted securely from vault and object storage.",
        )
    except DocumentVaultError as exc:
        _raise_http(exc)
