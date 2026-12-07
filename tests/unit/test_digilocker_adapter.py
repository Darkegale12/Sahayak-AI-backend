"""Unit tests for the modular DigiLocker adapter and consent tracking."""

from __future__ import annotations

import pytest

from app.integrations.government.digilocker import DigiLockerAdapter
from app.integrations.mongodb import MongoDBManager
from app.schemas.documents import DocumentType


@pytest.mark.asyncio
async def test_mock_digilocker_session_discover_fetch_and_revoke(monkeypatch: pytest.MonkeyPatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings().setu, "client_id", "")
    monkeypatch.setattr(get_settings().setu, "client_secret", "")
    monkeypatch.setattr(get_settings().setu, "product_instance_id", "")

    mongo = MongoDBManager(uri="mongodb://127.0.0.1:29999", db_name="test_sahayak_dl")
    adapter = DigiLockerAdapter(mongo=mongo)

    assert adapter.is_live_configured is False
    assert adapter.mode == "mock"

    session = await adapter.start_consent_session(
        citizen_id="cit-dl-1",
        scopes=[DocumentType.AADHAAR, DocumentType.INCOME_CERTIFICATE],
    )
    assert session["success"] is True
    assert session["mode"] == "mock"
    req_id = session["request_id"]
    assert "MOCK MODE" in (session["notice"] or "")

    status_res = await adapter.get_session_status(req_id, "cit-dl-1")
    assert status_res["mode"] == "mock"
    assert status_res["status"] == "authenticated_mock"

    docs = await adapter.discover_documents(req_id, "cit-dl-1")
    assert len(docs) >= 2
    assert all(d["mode"] == "mock" for d in docs)

    fetched = await adapter.fetch_document_payload(req_id, "cit-dl-1", DocumentType.AADHAAR)
    assert fetched["mode"] == "mock"
    assert fetched["is_authenticity_verified"] is False
    assert "XXXX-XXXX-" in fetched["fields"]["certificate_number"]

    # Another citizen cannot access this session
    with pytest.raises(PermissionError):
        await adapter.get_session_status(req_id, "cit-other")

    # Revoke consent and verify subsequent fetch is blocked
    revoked = await adapter.revoke_consent(req_id, "cit-dl-1")
    assert revoked["status"] == "revoked"
    with pytest.raises(PermissionError):
        await adapter.fetch_document_payload(req_id, "cit-dl-1", DocumentType.INCOME_CERTIFICATE)
