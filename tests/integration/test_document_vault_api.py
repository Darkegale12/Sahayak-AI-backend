"""Integration tests for Document Vault and DigiLocker REST APIs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

fitz = pytest.importorskip("fitz")

from app.api.deps import get_document_service
from app.config import get_settings


def _pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_document_vault_full_api_flow_and_isolation(test_client: TestClient):
    headers_a = {"X-Citizen-Id": "api-citizen-a"}
    headers_b = {"X-Citizen-Id": "api-citizen-b"}

    # 1. Unauthenticated request must fail with 401
    unauth = test_client.get("/api/v1/documents")
    assert unauth.status_code == 401

    # 2. Invalid file rejection (spoofed PDF)
    bad_upload = test_client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={"file": ("bad.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad_upload.status_code == 415

    # 3. Valid PDF upload
    pdf_bytes = _pdf(
        "RATION CARD\n"
        "Ration Card No: RC-MH-9091\n"
        "Full Name: Priya Deshmukh\n"
        "Address: Pune, Maharashtra - 411001\n"
    )
    up_res = test_client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={"file": ("ration.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 200
    up_body = up_res.json()
    assert up_body["reused"] is False
    doc_id = up_body["document"]["document_id"]
    assert up_body["document"]["doc_type"] == "ration_card"
    assert up_body["document"]["is_authenticity_verified"] is False

    # 4. Duplicate upload reuses existing document
    reuse_res = test_client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={"file": ("ration_dup.pdf", pdf_bytes, "application/pdf")},
    )
    assert reuse_res.status_code == 200
    assert reuse_res.json()["reused"] is True
    assert reuse_res.json()["document"]["document_id"] == doc_id

    # 5. List & metadata
    list_res = test_client.get("/api/v1/documents", headers=headers_a)
    assert list_res.status_code == 200
    assert any(d["document_id"] == doc_id for d in list_res.json()["documents"])

    meta_res = test_client.get(f"/api/v1/documents/{doc_id}", headers=headers_a)
    assert meta_res.status_code == 200

    # 6. Cross-citizen isolation -> 403
    forbidden_meta = test_client.get(f"/api/v1/documents/{doc_id}", headers=headers_b)
    assert forbidden_meta.status_code == 403
    forbidden_dl = test_client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_b)
    assert forbidden_dl.status_code == 403

    # 7. Secure download
    dl_res = test_client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_a)
    assert dl_res.status_code == 200
    assert dl_res.content == pdf_bytes

    # 8. Extract & Confirm
    ext_res = test_client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers_a)
    assert ext_res.status_code == 200

    conf_res = test_client.post(
        f"/api/v1/documents/{doc_id}/confirm",
        headers=headers_a,
        json={"confirmed_fields": {"full_name": "Priya Deshmukh"}},
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["document"]["status"] == "confirmed"

    # 9. Verify endpoint never treats OCR as authentic government proof
    ver_res = test_client.get(f"/api/v1/documents/{doc_id}/verify", headers=headers_a)
    assert ver_res.status_code == 200
    assert ver_res.json()["is_authenticity_verified"] is False
    assert ver_res.json()["source"] == "upload"

    # 10. Confirmed citizen details aggregation
    details_res = test_client.get("/api/v1/documents/confirmed-details", headers=headers_a)
    assert details_res.status_code == 200
    assert details_res.json()["facts"]["full_name"] == "Priya Deshmukh"

    # 11. Delete document
    del_res = test_client.delete(f"/api/v1/documents/{doc_id}", headers=headers_a)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert test_client.get(f"/api/v1/documents/{doc_id}", headers=headers_a).status_code == 404


def test_digilocker_mock_api_flow_and_source_separation(test_client: TestClient):
    headers = {"X-Citizen-Id": "api-citizen-dl"}
    other_headers = {"X-Citizen-Id": "api-citizen-other"}

    start_res = test_client.post(
        "/api/v1/digilocker/start",
        headers=headers,
        json={"scopes": ["aadhaar", "income_certificate"]},
    )
    assert start_res.status_code == 200
    start_body = start_res.json()
    assert start_body["mode"] == "mock"
    req_id = start_body["request_id"]

    # Cross-citizen access blocked
    assert test_client.get(f"/api/v1/digilocker/status/{req_id}", headers=other_headers).status_code == 403

    status_res = test_client.get(f"/api/v1/digilocker/status/{req_id}", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["mode"] == "mock"

    docs_res = test_client.get(f"/api/v1/digilocker/documents/{req_id}", headers=headers)
    assert docs_res.status_code == 200
    assert len(docs_res.json()["documents"]) >= 2

    fetch_res = test_client.get(f"/api/v1/digilocker/aadhaar/{req_id}", headers=headers)
    assert fetch_res.status_code == 200
    body = fetch_res.json()
    assert body["mode"] == "mock"
    assert body["source"] == "digilocker"
    assert body["is_authenticity_verified"] is False
    assert body["document"]["source"] == "digilocker"

    # Clean up cached service state isn't needed, verify deletion works
    dl_doc_id = body["document"]["document_id"]
    assert test_client.delete(f"/api/v1/documents/{dl_doc_id}", headers=headers).status_code == 200


def test_supabase_jwt_auth_when_secret_configured(test_client: TestClient, monkeypatch):
    settings = get_settings()
    secret = "test-super-secret-supabase-jwt-key-32bytes"
    from pydantic import SecretStr

    monkeypatch.setattr(settings.auth, "supabase_jwt_secret", SecretStr(secret))

    token = jwt.encode(
        {
            "sub": "jwt-citizen-99",
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        secret,
        algorithm="HS256",
    )

    res = test_client.get(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["citizen_id"] == "jwt-citizen-99"

    bad_res = test_client.get(
        "/api/v1/documents",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert bad_res.status_code == 401

    # Ensure get_document_service is callable cleanly
    assert get_document_service() is not None


def test_production_jwt_verifies_audience_and_blocks_dev_header(test_client: TestClient, monkeypatch):
    from pydantic import SecretStr

    settings = get_settings()
    secret = "test-super-secret-supabase-jwt-key-32bytes"
    monkeypatch.setattr(settings.auth, "supabase_jwt_secret", SecretStr(secret))
    monkeypatch.setattr(settings.app, "app_env", "production")

    # Dev header must be rejected in production
    dev_header_res = test_client.get(
        "/api/v1/documents",
        headers={"X-Citizen-Id": "spoofed-citizen"},
    )
    assert dev_header_res.status_code == 401

    # DigiLocker without auth header must return 401
    dl_unauth = test_client.post("/api/v1/digilocker/start", json={"scopes": ["aadhaar"]})
    assert dl_unauth.status_code == 401

    # Token with wrong audience must be rejected in production
    wrong_aud_token = jwt.encode(
        {
            "sub": "jwt-citizen-99",
            "aud": "wrong-audience",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        secret,
        algorithm="HS256",
    )
    wrong_aud_res = test_client.get(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {wrong_aud_token}"},
    )
    assert wrong_aud_res.status_code == 401

    # Valid authenticated audience succeeds in production
    valid_token = jwt.encode(
        {
            "sub": "jwt-citizen-prod",
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        secret,
        algorithm="HS256",
    )
    ok_res = test_client.get(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["citizen_id"] == "jwt-citizen-prod"
