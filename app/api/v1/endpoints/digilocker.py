"""
Sahayak AI Engine — DigiLocker Requester Endpoints.

Layer:
    Core → API → v1 → DigiLocker

Endpoints:
    POST   /api/v1/digilocker/start                  Start DigiLocker consent session
    GET    /api/v1/digilocker/status/{request_id}    Check consent status (ownership-checked)
    GET    /api/v1/digilocker/documents/{request_id} Discover issued documents in session
    GET    /api/v1/digilocker/aadhaar/{request_id}   Fetch Aadhaar into vault
    POST   /api/v1/digilocker/fetch/{request_id}     Fetch any consented document into vault
    POST   /api/v1/digilocker/revoke/{request_id}    Revoke DigiLocker consent
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import (
    get_current_citizen_id,
    get_digilocker_adapter,
    get_document_service,
)
from app.integrations.government.digilocker import DigiLockerAdapter
from app.observability.logging import get_logger
from app.schemas.documents import (
    DigiLockerFetchRequest,
    DigiLockerFetchResponse,
    DigiLockerStartRequest,
    DigiLockerStartResponse,
    DigiLockerStatusResponse,
    DocumentSource,
    DocumentType,
)
from app.services.document_service import DocumentService, DocumentVaultError

logger = get_logger(__name__)

router = APIRouter(prefix="/digilocker", tags=["DigiLocker Integration"])


@router.post("/start", response_model=DigiLockerStartResponse, summary="Start DigiLocker Consent Session")
async def start_digilocker_session(
    payload: DigiLockerStartRequest | None = None,
    redirect_url: str | None = Query(default=None),
    citizen_id: str = Depends(get_current_citizen_id),
    adapter: DigiLockerAdapter = Depends(get_digilocker_adapter),
) -> DigiLockerStartResponse:
    """Initiate a Setu/DigiLocker consent session (or clearly labeled mock when unconfigured)."""
    req = payload or DigiLockerStartRequest(redirect_url=redirect_url)
    effective_redirect = req.redirect_url or redirect_url
    try:
        res = await adapter.start_consent_session(
            citizen_id=citizen_id,
            redirect_url=effective_redirect,
            scopes=req.scopes,
            purpose=req.purpose,
        )
        return DigiLockerStartResponse(**res)
    except httpx.HTTPStatusError as exc:
        logger.error("digilocker_start_http_error", status_code=exc.response.status_code)
        raise HTTPException(status_code=exc.response.status_code, detail="DigiLocker provider rejected request.") from exc
    except httpx.RequestError as exc:
        logger.error("digilocker_network_error", error=str(exc))
        raise HTTPException(status_code=502, detail="Unable to reach DigiLocker provider.") from exc


@router.get("/status/{request_id}", response_model=DigiLockerStatusResponse, summary="Get DigiLocker Consent Status")
async def get_digilocker_status(
    request_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    adapter: DigiLockerAdapter = Depends(get_digilocker_adapter),
) -> DigiLockerStatusResponse:
    """Check whether citizen completed DigiLocker consent (ownership-verified)."""
    try:
        res = await adapter.get_session_status(request_id=request_id, citizen_id=citizen_id)
        return DigiLockerStatusResponse(**res)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="Invalid or expired DigiLocker request.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to reach DigiLocker provider.") from exc


@router.get("/documents/{request_id}", summary="Discover Issued DigiLocker Documents")
async def list_digilocker_documents(
    request_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    adapter: DigiLockerAdapter = Depends(get_digilocker_adapter),
) -> dict[str, Any]:
    """List issued documents available in the citizen's consented DigiLocker session."""
    try:
        docs = await adapter.discover_documents(request_id=request_id, citizen_id=citizen_id)
        return {"request_id": request_id, "mode": adapter.mode, "documents": docs}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="DigiLocker provider rejected document listing.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to reach DigiLocker provider.") from exc


@router.get("/aadhaar/{request_id}", response_model=DigiLockerFetchResponse, summary="Fetch Aadhaar from DigiLocker into Vault")
async def get_digilocker_aadhaar(
    request_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DigiLockerFetchResponse:
    """Fetch Aadhaar data from DigiLocker (live or mock) and persist in vault with source='digilocker'."""
    try:
        meta, mode = await service.ingest_digilocker_document(
            request_id=request_id,
            citizen_id=citizen_id,
            doc_type=DocumentType.AADHAAR,
        )
        return DigiLockerFetchResponse(
            mode="live_setu" if mode == "live_setu" else "mock",
            source=DocumentSource.DIGILOCKER,
            is_authenticity_verified=meta.is_authenticity_verified,
            document=meta,
            message=(
                "Verified Aadhaar fetched via live Setu DigiLocker."
                if mode == "live_setu"
                else "MOCK MODE: Simulated Aadhaar ingested (live credentials not configured)."
            ),
        )
    except DocumentVaultError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="DigiLocker provider rejected document fetch.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to reach DigiLocker provider.") from exc


@router.post("/fetch/{request_id}", response_model=DigiLockerFetchResponse, summary="Fetch Consented DigiLocker Document into Vault")
async def fetch_digilocker_document(
    request_id: str,
    payload: DigiLockerFetchRequest,
    citizen_id: str = Depends(get_current_citizen_id),
    service: DocumentService = Depends(get_document_service),
) -> DigiLockerFetchResponse:
    """Fetch any consented issued document from DigiLocker into the citizen vault."""
    try:
        meta, mode = await service.ingest_digilocker_document(
            request_id=request_id,
            citizen_id=citizen_id,
            doc_type=payload.doc_type,
            doc_uri=payload.doc_uri,
        )
        return DigiLockerFetchResponse(
            mode="live_setu" if mode == "live_setu" else "mock",
            source=DocumentSource.DIGILOCKER,
            is_authenticity_verified=meta.is_authenticity_verified,
            document=meta,
            message=(
                f"Verified {payload.doc_type.value} fetched via live Setu DigiLocker."
                if mode == "live_setu"
                else f"MOCK MODE: Simulated {payload.doc_type.value} ingested (live credentials not configured)."
            ),
        )
    except DocumentVaultError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="DigiLocker provider rejected document fetch.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to reach DigiLocker provider.") from exc


@router.post("/revoke/{request_id}", summary="Revoke DigiLocker Consent")
async def revoke_digilocker_consent(
    request_id: str,
    citizen_id: str = Depends(get_current_citizen_id),
    adapter: DigiLockerAdapter = Depends(get_digilocker_adapter),
) -> dict[str, Any]:
    """Revoke DigiLocker consent for DPDP compliance."""
    try:
        updated = await adapter.revoke_consent(request_id=request_id, citizen_id=citizen_id)
        return {"request_id": request_id, "status": updated.get("status", "revoked")}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
