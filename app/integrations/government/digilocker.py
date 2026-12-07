"""
Sahayak AI Engine — Modular DigiLocker Requester Adapter.

Layer:
    Core → Integrations → Government → DigiLocker

Responsibility:
    Provides a modular adapter implementing `GovernmentDocumentProvider` for
    official DigiLocker / Setu Requester workflows:
      1. Consent session initiation (redirect URL + scopes + purpose)
      2. Session ownership binding (`request_id` <-> `citizen_id`)
      3. Consent status verification & audit logging (`digilocker_consents`)
      4. Document discovery and fetching (Aadhaar KYC & issued certificates)
      5. Clear separation between live Setu/DigiLocker pulls and mock mode
         when organizational credentials are unavailable.

IMPORTANT:
    Real DigiLocker integration requires organizational onboarding with
    DigiLocker / API Setu / Setu and valid server-side credentials.
    When credentials are absent or unconfigured, `MockDigiLockerAdapter`
    returns clearly labeled mock payloads with `mode="mock"` and
    `is_authenticity_verified=False` so simulated responses are never
    misrepresented as authentic government verification.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.integrations.government.base import GovernmentDocumentProvider
from app.integrations.mongodb import MongoDBManager
from app.integrations.redis.client import RedisClient
from app.observability.logging import get_logger
from app.schemas.documents import DocumentType

logger = get_logger(__name__)

# Mapping from Sahayak DocumentType to DigiLocker / API Setu doctype codes
DIGILOCKER_DOCTYPE_MAP: dict[DocumentType, str] = {
    DocumentType.AADHAAR: "ADHAR",
    DocumentType.PAN: "PANCR",
    DocumentType.DRIVING_LICENSE: "DRVLC",
    DocumentType.INCOME_CERTIFICATE: "INCER",
    DocumentType.CASTE_CERTIFICATE: "CASTE",
    DocumentType.DOMICILE_CERTIFICATE: "DOMIC",
    DocumentType.RATION_CARD: "RATCR",
    DocumentType.DISABILITY_CERTIFICATE: "DISAB",
    DocumentType.EDUCATION_CERTIFICATE: "SSCER",
}


def _mask_aadhaar_digits(raw_value: str) -> str:
    digits = "".join(ch for ch in raw_value if ch.isdigit())
    if len(digits) >= 4:
        return f"XXXX-XXXX-{digits[-4:]}"
    return "XXXX-XXXX-0000"


class DigiLockerAdapter(GovernmentDocumentProvider):
    """Modular DigiLocker adapter supporting live Setu API and safe mock mode."""

    def __init__(
        self,
        mongo: MongoDBManager,
        redis_client: RedisClient | None = None,
    ) -> None:
        self._mongo = mongo
        self._redis = redis_client
        self._memory_sessions: dict[str, dict[str, Any]] = {}

    @property
    def is_live_configured(self) -> bool:
        """True only when non-placeholder Setu/DigiLocker credentials are configured."""
        return get_settings().setu.is_configured

    @property
    def mode(self) -> str:
        return "live_setu" if self.is_live_configured else "mock"

    def _prune_expired_memory_sessions(self, now: datetime | None = None) -> None:
        """Evict expired in-memory sessions to prevent unbounded memory growth."""
        current = now or datetime.now(timezone.utc)
        expired_keys: list[str] = []
        for req_id, entry in self._memory_sessions.items():
            exp_raw = entry.get("expires_at")
            if isinstance(exp_raw, str):
                try:
                    if datetime.fromisoformat(exp_raw) <= current:
                        expired_keys.append(req_id)
                except ValueError:
                    expired_keys.append(req_id)
        for req_id in expired_keys:
            self._memory_sessions.pop(req_id, None)

    @staticmethod
    def _is_not_expired(expires_at_raw: Any) -> bool:
        if not expires_at_raw or not isinstance(expires_at_raw, str):
            return True
        try:
            exp = datetime.fromisoformat(expires_at_raw.replace("Z", "+00:00"))
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            return exp > datetime.now(timezone.utc)
        except ValueError:
            return True

    async def _bind_session(self, request_id: str, citizen_id: str, ttl_seconds: int) -> None:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=ttl_seconds)
        payload = {
            "citizen_id": citizen_id,
            "created_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "mode": self.mode,
        }
        if self._redis and self._redis.is_connected:
            await self._redis.set(
                f"dl:sess:{request_id}",
                json.dumps(payload),
                ttl_seconds=ttl_seconds,
            )
        else:
            self._prune_expired_memory_sessions(now)
            self._memory_sessions[request_id] = payload

    async def _verify_session_owner(self, request_id: str, citizen_id: str) -> bool:
        """Ensure the DigiLocker session belongs to the requesting citizen and is not expired."""
        if self._redis and self._redis.is_connected:
            raw = await self._redis.get(f"dl:sess:{request_id}")
            if raw:
                data = json.loads(raw)
                return bool(
                    data.get("citizen_id") == citizen_id
                    and self._is_not_expired(data.get("expires_at"))
                )

        self._prune_expired_memory_sessions()
        mem = self._memory_sessions.get(request_id)
        if mem:
            return bool(
                mem.get("citizen_id") == citizen_id
                and self._is_not_expired(mem.get("expires_at"))
            )

        consent = self._mongo.get_digilocker_consent(request_id)
        if consent:
            return bool(
                consent.get("citizen_id") == citizen_id
                and consent.get("status") != "revoked"
                and self._is_not_expired(consent.get("expires_at"))
            )
        return False

    async def start_consent_session(
        self,
        citizen_id: str,
        redirect_url: str | None = None,
        scopes: list[DocumentType] | None = None,
        purpose: str = "scheme_eligibility_and_application",
    ) -> dict[str, Any]:
        """Initiate a DigiLocker consent session (live Setu or clearly labeled mock)."""
        settings = get_settings()
        scope_values = [s.value for s in (scopes or [DocumentType.AADHAAR])]
        cb_url = redirect_url or settings.setu.redirect_url
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=settings.setu.session_ttl_seconds)

        if self.is_live_configured:
            base_url = settings.setu.base_url.rstrip("/")
            endpoint = f"{base_url}/api/digilocker/"
            headers = settings.setu.get_headers()
            logger.info("digilocker_live_session_creating", citizen_id=citizen_id)

            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(endpoint, json={"redirectUrl": cb_url}, headers=headers)
                res.raise_for_status()
                data = res.json()

            request_id = str(data.get("id"))
            consent_url = data.get("url")
            status = str(data.get("status", "unauthenticated"))
            valid_upto = data.get("validUpto") or expires_at.isoformat()
            notice = None
        else:
            if not settings.setu.use_mock_when_unconfigured:
                raise RuntimeError(
                    "DigiLocker credentials are not configured and mock fallback is disabled."
                )
            request_id = f"mock-dl-{uuid.uuid4().hex[:12]}"
            consent_url = f"{cb_url}&request_id={request_id}&mock_consent=true"
            status = "mock_consent_ready"
            valid_upto = expires_at.isoformat()
            notice = (
                "MOCK MODE: DigiLocker/Setu onboarding credentials are not configured. "
                "Returned session is simulated for development/testing only."
            )
            logger.info("digilocker_mock_session_created", citizen_id=citizen_id, request_id=request_id)

        await self._bind_session(request_id, citizen_id, settings.setu.session_ttl_seconds)
        self._mongo.upsert_digilocker_consent(
            {
                "setu_request_id": request_id,
                "citizen_id": citizen_id,
                "schema_version": 1,
                "mode": self.mode,
                "status": "initiated",
                "purpose": purpose,
                "scopes": scope_values,
                "documents_fetched": [],
                "consent_granted_at": None,
                "consent_revoked_at": None,
                "expires_at": valid_upto,
                "created_at": now.isoformat(),
            }
        )

        return {
            "success": True,
            "mode": self.mode,
            "request_id": request_id,
            "status": status,
            "consent_url": consent_url,
            "valid_upto": valid_upto,
            "notice": notice,
        }

    async def get_session_status(self, request_id: str, citizen_id: str) -> dict[str, Any]:
        """Check DigiLocker consent status after verifying citizen ownership."""
        if not await self._verify_session_owner(request_id, citizen_id):
            raise PermissionError("DigiLocker session does not belong to the authenticated citizen.")

        consent = self._mongo.get_digilocker_consent(request_id) or {}
        if self.is_live_configured and not request_id.startswith("mock-dl-"):
            settings = get_settings()
            endpoint = f"{settings.setu.base_url.rstrip('/')}/api/digilocker/{request_id}/status"
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.get(endpoint, headers=settings.setu.get_headers())
                res.raise_for_status()
                data = res.json()
            status = str(data.get("status", "unknown"))
            granted_at = (
                datetime.now(timezone.utc).isoformat()
                if status.lower() in {"authenticated", "completed", "approved"}
                else consent.get("consent_granted_at")
            )
            self._mongo.upsert_digilocker_consent(
                {
                    **consent,
                    "setu_request_id": request_id,
                    "citizen_id": citizen_id,
                    "status": "completed" if granted_at else status.lower(),
                    "consent_granted_at": granted_at,
                }
            )
            return {
                "request_id": request_id,
                "citizen_id": citizen_id,
                "mode": "live_setu",
                "status": status,
                "scopes": consent.get("scopes", []),
                "consent_granted_at": granted_at,
                "notice": None,
            }

        # Mock consent auto-completes on status poll for deterministic testing
        now_iso = datetime.now(timezone.utc).isoformat()
        self._mongo.upsert_digilocker_consent(
            {
                **consent,
                "setu_request_id": request_id,
                "citizen_id": citizen_id,
                "status": "completed",
                "consent_granted_at": consent.get("consent_granted_at") or now_iso,
            }
        )
        return {
            "request_id": request_id,
            "citizen_id": citizen_id,
            "mode": "mock",
            "status": "authenticated_mock",
            "scopes": consent.get("scopes", ["aadhaar"]),
            "consent_granted_at": consent.get("consent_granted_at") or now_iso,
            "notice": "MOCK MODE: Simulated DigiLocker consent completion (not an official UIDAI/MeitY verification).",
        }

    async def discover_documents(self, request_id: str, citizen_id: str) -> list[dict[str, Any]]:
        """Discover issued documents available in the consented DigiLocker session."""
        if not await self._verify_session_owner(request_id, citizen_id):
            raise PermissionError("DigiLocker session does not belong to the authenticated citizen.")

        if self.is_live_configured and not request_id.startswith("mock-dl-"):
            settings = get_settings()
            endpoint = f"{settings.setu.base_url.rstrip('/')}/api/digilocker/{request_id}/documents"
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.get(endpoint, headers=settings.setu.get_headers())
                res.raise_for_status()
                payload = res.json()
            return list(payload.get("documents", payload if isinstance(payload, list) else []))

        return [
            {
                "doc_type": DocumentType.AADHAAR.value,
                "digilocker_doctype": "ADHAR",
                "uri": f"in.gov.uidai-ADHAR-{hashlib.sha256(citizen_id.encode()).hexdigest()[:10]}",
                "name": "Aadhaar Card (Mock DigiLocker)",
                "issuer": "UIDAI (Mock Sandbox)",
                "mode": "mock",
            },
            {
                "doc_type": DocumentType.INCOME_CERTIFICATE.value,
                "digilocker_doctype": "INCER",
                "uri": f"in.gov.state-INCER-{hashlib.sha256(citizen_id.encode()).hexdigest()[:10]}",
                "name": "Income Certificate (Mock DigiLocker)",
                "issuer": "State Revenue Department (Mock Sandbox)",
                "mode": "mock",
            },
        ]

    async def fetch_document_payload(
        self,
        request_id: str,
        citizen_id: str,
        doc_type: DocumentType = DocumentType.AADHAAR,
        doc_uri: str | None = None,
    ) -> dict[str, Any]:
        """Fetch verified (live) or simulated (mock) document data & bytes from DigiLocker."""
        if not await self._verify_session_owner(request_id, citizen_id):
            raise PermissionError("DigiLocker session does not belong to the authenticated citizen.")

        consent = self._mongo.get_digilocker_consent(request_id) or {}
        if consent.get("status") == "revoked":
            raise PermissionError("DigiLocker consent has been revoked by the citizen.")

        now_iso = datetime.now(timezone.utc).isoformat()

        if self.is_live_configured and not request_id.startswith("mock-dl-"):
            settings = get_settings()
            base_url = settings.setu.base_url.rstrip("/")
            headers = settings.setu.get_headers()

            if doc_type == DocumentType.AADHAAR:
                endpoint = f"{base_url}/api/digilocker/{request_id}/aadhaar"
                async with httpx.AsyncClient(timeout=30.0) as client:
                    res = await client.get(endpoint, headers=headers)
                    res.raise_for_status()
                    raw = res.json()

                masked = _mask_aadhaar_digits(str(raw.get("aadhaar", {}).get("id", "0000")))
                addr = raw.get("aadhaar", {}).get("address", {})
                addr_str = ", ".join(
                    str(v)
                    for v in [addr.get("house"), addr.get("street"), addr.get("dist"), addr.get("state"), addr.get("pc")]
                    if v
                )
                fields = {
                    "full_name": str(raw.get("aadhaar", {}).get("name", "")),
                    "date_of_birth": str(raw.get("aadhaar", {}).get("dateOfBirth", "")),
                    "address": addr_str,
                    "certificate_number": masked,
                }
                content_bytes = json.dumps({"source": "digilocker_live", "fields": fields}).encode("utf-8")
                uri = doc_uri or f"in.gov.uidai-ADHAR-{request_id}"
            else:
                target_uri = doc_uri or DIGILOCKER_DOCTYPE_MAP.get(doc_type, "OTHER")
                endpoint = f"{base_url}/api/digilocker/{request_id}/document"
                async with httpx.AsyncClient(timeout=30.0) as client:
                    res = await client.post(
                        endpoint,
                        json={"uri": target_uri, "format": "pdf"},
                        headers=headers,
                    )
                    res.raise_for_status()
                    content_bytes = res.content
                fields = {}
                uri = target_uri

            result = {
                "mode": "live_setu",
                "is_authenticity_verified": True,
                "doc_type": doc_type,
                "digilocker_uri": uri,
                "fields": fields,
                "content_bytes": content_bytes,
                "mime_type": "application/pdf" if doc_type != DocumentType.AADHAAR else "application/json",
                "filename": f"digilocker_{doc_type.value}.{'json' if doc_type == DocumentType.AADHAAR else 'pdf'}",
                "notice": None,
            }
        else:
            # Clearly labeled mock payload
            mock_fields = self._build_mock_fields(citizen_id, doc_type)
            uri = doc_uri or f"mock://digilocker/{doc_type.value}/{request_id}"
            payload_json = {
                "mock": True,
                "notice": "Simulated DigiLocker response; real credentials required for official verification.",
                "doc_type": doc_type.value,
                "uri": uri,
                "fields": mock_fields,
            }
            result = {
                "mode": "mock",
                "is_authenticity_verified": False,
                "doc_type": doc_type,
                "digilocker_uri": uri,
                "fields": mock_fields,
                "content_bytes": json.dumps(payload_json, indent=2).encode("utf-8"),
                "mime_type": "application/json",
                "filename": f"mock_digilocker_{doc_type.value}.json",
                "notice": (
                    "MOCK MODE: Simulated DigiLocker fetch. Do not treat as authentic "
                    "government verification without live Setu/DigiLocker credentials."
                ),
            }

        fetched_list = list(consent.get("documents_fetched", []))
        fetched_list.append(
            {
                "doc_type": doc_type.value,
                "uri": result["digilocker_uri"],
                "fetched_at": now_iso,
                "mode": result["mode"],
            }
        )
        self._mongo.upsert_digilocker_consent(
            {
                **consent,
                "setu_request_id": request_id,
                "citizen_id": citizen_id,
                "status": "completed",
                "consent_granted_at": consent.get("consent_granted_at") or now_iso,
                "documents_fetched": fetched_list,
            }
        )
        return result

    def _build_mock_fields(self, citizen_id: str, doc_type: DocumentType) -> dict[str, str]:
        """Build deterministic mock document fields for local dev/testing."""
        profile = self._mongo.get_user_profile(citizen_id)
        name = profile.get("name", "Demo Citizen") if profile else "Demo Citizen"
        address = (
            profile.get("full_address", "Rampur Village, Varanasi, Uttar Pradesh - 221003")
            if profile
            else "Rampur Village, Varanasi, Uttar Pradesh - 221003"
        )
        suffix = hashlib.sha256(citizen_id.encode()).hexdigest()[:4].upper()

        if doc_type == DocumentType.AADHAAR:
            return {
                "full_name": name,
                "date_of_birth": "1990-01-15",
                "address": address,
                "certificate_number": f"XXXX-XXXX-{hashlib.sha256(citizen_id.encode()).hexdigest()[:4].upper()}",
            }
        if doc_type == DocumentType.INCOME_CERTIFICATE:
            return {
                "full_name": name,
                "annual_income": "150000",
                "certificate_number": f"MOCK-INC-{suffix}",
                "issue_date": "2026-03-01",
                "expiry_date": "2027-03-31",
            }
        if doc_type == DocumentType.CASTE_CERTIFICATE:
            return {
                "full_name": name,
                "caste_category": "OBC",
                "certificate_number": f"MOCK-CAST-{suffix}",
                "issue_date": "2025-06-15",
            }
        return {
            "full_name": name,
            "certificate_number": f"MOCK-{doc_type.value[:4].upper()}-{suffix}",
            "address": address,
            "issue_date": "2026-01-10",
        }

    async def revoke_consent(self, request_id: str, citizen_id: str) -> dict[str, Any]:
        """Revoke a citizen's DigiLocker consent record for DPDP compliance."""
        if not await self._verify_session_owner(request_id, citizen_id):
            raise PermissionError("DigiLocker session does not belong to the authenticated citizen.")

        consent = self._mongo.get_digilocker_consent(request_id) or {}
        now_iso = datetime.now(timezone.utc).isoformat()
        updated = self._mongo.upsert_digilocker_consent(
            {
                **consent,
                "setu_request_id": request_id,
                "citizen_id": citizen_id,
                "status": "revoked",
                "consent_revoked_at": now_iso,
            }
        )
        return updated

    async def fetch_document(
        self, document_type: str, citizen_id: str, auth_token: str
    ) -> bytes | None:
        """Implement `GovernmentDocumentProvider.fetch_document` contract."""
        try:
            doc_enum = DocumentType(document_type)
        except ValueError:
            doc_enum = DocumentType.OTHER
        payload = await self.fetch_document_payload(
            request_id=auth_token,
            citizen_id=citizen_id,
            doc_type=doc_enum,
        )
        return payload.get("content_bytes")
