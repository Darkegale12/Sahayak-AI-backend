"""
Setu DigiLocker Sandbox Endpoints for Sahayak AI Engine.

Endpoints:
- POST /api/v1/digilocker/start         : Generates Setu consent URL
- GET  /api/v1/digilocker/status/{id}   : Checks verification status
- GET  /api/v1/digilocker/aadhaar/{id}  : Fetches verified Aadhaar details
- GET  /api/v1/digilocker/document/{id}/{doc_id}: Downloads verified document XML/PDF
"""

from typing import Any, Dict, Optional
import httpx
from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from app.config import get_settings

router = APIRouter(prefix="/digilocker", tags=["DigiLocker Integration"])


async def _get_headers() -> Dict[str, str]:
    settings = get_settings()
    return settings.setu.get_headers()


@router.post("/start", summary="Start DigiLocker Verification Session")
async def start_digilocker_session(redirect_url: Optional[str] = None) -> Dict[str, Any]:
    """Generates official Setu DigiLocker Sandbox consent URL."""
    settings = get_settings()
    base_url = settings.setu.base_url.rstrip("/")
    endpoint = f"{base_url}/api/digilocker/"

    cb_url = redirect_url or "http://localhost:8443/dashboard?digilocker=success"
    headers = settings.setu.get_headers()

    logger.info(f"🔑 [DigiLocker] Creating Setu request with callback: {cb_url}")

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.post(endpoint, json={"redirectUrl": cb_url}, headers=headers)
            if not res.is_success:
                logger.error(f"Setu error code={res.status_code} body={res.text}")
                raise HTTPException(status_code=res.status_code, detail=res.text)
            data = res.json()
            logger.info(f"✅ [DigiLocker] Session created: ID={data.get('id')}")
            return {
                "success": True,
                "id": data.get("id"),
                "status": data.get("status"),
                "url": data.get("url"),
                "validUpto": data.get("validUpto"),
            }
        except httpx.RequestError as exc:
            logger.error(f"Setu network error: {exc}")
            raise HTTPException(status_code=502, detail="Unable to connect to Setu Sandbox API.")


@router.get("/status/{request_id}", summary="Get DigiLocker Consent Status")
async def get_digilocker_status(request_id: str) -> Dict[str, Any]:
    """Checks whether citizen completed DigiLocker consent."""
    settings = get_settings()
    base_url = settings.setu.base_url.rstrip("/")
    endpoint = f"{base_url}/api/digilocker/{request_id}/status"
    headers = settings.setu.get_headers()

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.get(endpoint, headers=headers)
            if not res.is_success:
                raise HTTPException(status_code=res.status_code, detail="Invalid request ID or expired.")
            return res.json()
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"Setu network error: {exc}")


@router.get("/aadhaar/{request_id}", summary="Fetch Verified Aadhaar from DigiLocker")
async def get_digilocker_aadhaar(request_id: str) -> Dict[str, Any]:
    """Fetches verified Aadhaar details after consent."""
    settings = get_settings()
    base_url = settings.setu.base_url.rstrip("/")
    endpoint = f"{base_url}/api/digilocker/{request_id}/aadhaar"
    headers = settings.setu.get_headers()

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.get(endpoint, headers=headers)
            if not res.is_success:
                raise HTTPException(status_code=res.status_code, detail="Failed to fetch Aadhaar data.")
            data = res.json()
            logger.info(f"📄 [DigiLocker] Aadhaar data retrieved for session {request_id}")
            return data
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"Setu network error: {exc}")
