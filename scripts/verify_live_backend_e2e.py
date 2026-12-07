"""
Real Live Backend End-to-End Verification Script (All 4 Features Integrated).

Starts a real `uvicorn app.main:app` FastAPI server on 127.0.0.1:8011, waits for
health readiness, executes real HTTP requests covering:
  1. Server probes (/ , /health , /api/v1/health , /liveness , /readiness)
  2. Feature 4 + Core DB Seeding & Scholarship-to-Schemes Bridge
  3. Feature 2 (Document Vault auth, validation, upload, dedup, isolation, confirm, sync)
  4. Feature 1 (Discovery & Query Intent, ADK Orchestrator, Guardrails, PII Masking)
  5. Feature 3 (Deterministic Eligibility Engine, cache hit, language cache isolation,
     and cache invalidation on document delete)
  6. 2-Agent Evaluation + Application Draft + Submission + MongoDB Tracking

Cleanly terminates uvicorn on exit.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import time
from typing import Any

import httpx
from PIL import Image

BASE_URL = "http://127.0.0.1:8011"


def _make_valid_png() -> bytes:
    img = Image.new("RGB", (600, 400), color=(245, 245, 245))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _wait_for_server(client: httpx.Client, proc: subprocess.Popen[bytes], timeout_s: float = 35.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: str = "no response"
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"uvicorn exited early with code {proc.returncode}.")
        try:
            r = client.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return
            last_err = f"HTTP {r.status_code}: {r.text[:200]}"
        except Exception as exc:
            last_err = repr(exc)
        time.sleep(0.5)
    raise RuntimeError(f"Live uvicorn server failed to become ready within {timeout_s}s: {last_err}")


def main() -> int:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.environ.copy()
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8011",
            "--log-level",
            "warning",
        ],
        cwd=repo_root,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    results: list[tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        status = "PASS" if ok else "FAIL"
        results.append((name, ok, detail))
        print(f"[{status}] {name}: {detail}")

    try:
        with httpx.Client(timeout=90.0, trust_env=False) as client:
            _wait_for_server(client, proc)

            # ── 1. Health & Probes ───────────────────────────────────
            for path in ["/", "/health", "/api/v1/health", "/liveness", "/readiness"]:
                r = client.get(f"{BASE_URL}{path}")
                record(f"GET {path}", r.status_code == 200, f"HTTP {r.status_code}")

            # ── 2. Seed DB + Bridge Feature 4 Scholarships ───────────
            r = client.post(f"{BASE_URL}/api/v1/sahayak/seed", params={"include_scholarships": True})
            seed_body: dict[str, Any] = r.json() if r.status_code == 200 else {}
            synced = seed_body.get("synced_scholarship_scheme_ids", [])
            record(
                "POST /api/v1/sahayak/seed (with scholarship bridge)",
                r.status_code == 200 and len(synced) == 3,
                f"HTTP {r.status_code}, base_schemes={len(seed_body.get('seeded_scheme_ids', []))}, synced_scholarships={synced}",
            )

            schemes_r = client.get(f"{BASE_URL}/api/v1/sahayak/schemes")
            schemes_list = schemes_r.json() if schemes_r.status_code == 200 else []
            record(
                "GET /api/v1/sahayak/schemes (unified catalog)",
                schemes_r.status_code == 200 and len(schemes_list) >= 7,
                f"HTTP {schemes_r.status_code}, total_schemes={len(schemes_list)}",
            )

            # ── 3. Feature 2: Document Vault Flow ────────────────────
            unauth = client.get(f"{BASE_URL}/api/v1/documents")
            record("GET /api/v1/documents (unauthenticated -> 401)", unauth.status_code == 401, f"HTTP {unauth.status_code}")

            headers_student = {"X-Citizen-Id": "user_teenage_student"}
            headers_other = {"X-Citizen-Id": "user_male_farmer"}

            bad_up = client.post(
                f"{BASE_URL}/api/v1/documents/upload",
                headers=headers_student,
                files={"file": ("spoof.pdf", b"NOT_A_REAL_PDF", "application/pdf")},
            )
            record("POST /api/v1/documents/upload (spoofed PDF -> 415)", bad_up.status_code == 415, f"HTTP {bad_up.status_code}")

            png_bytes = _make_valid_png()
            up_r = client.post(
                f"{BASE_URL}/api/v1/documents/upload",
                headers=headers_student,
                files={"file": ("income_cert.png", png_bytes, "image/png")},
                data={"expected_type": "income_certificate", "run_ocr": "false", "reuse_existing": "false"},
            )
            up_body = up_r.json() if up_r.status_code == 200 else {}
            doc_id = (up_body.get("document") or {}).get("document_id", "")
            record(
                "POST /api/v1/documents/upload (valid PNG -> Vault)",
                up_r.status_code == 200 and bool(doc_id),
                f"HTTP {up_r.status_code}, doc_id={doc_id}, reused={up_body.get('reused')}",
            )

            dedup_r = client.post(
                f"{BASE_URL}/api/v1/documents/upload",
                headers=headers_student,
                files={"file": ("income_cert.png", png_bytes, "image/png")},
                data={"expected_type": "income_certificate", "run_ocr": "false", "reuse_existing": "true"},
            )
            dedup_body = dedup_r.json() if dedup_r.status_code == 200 else {}
            record(
                "POST /api/v1/documents/upload (SHA-256 dedup reuse)",
                dedup_r.status_code == 200 and dedup_body.get("reused") is True,
                f"HTTP {dedup_r.status_code}, reused={dedup_body.get('reused')}",
            )

            iso_r = client.get(f"{BASE_URL}/api/v1/documents/{doc_id}", headers=headers_other)
            record(
                "GET /api/v1/documents/{id} (cross-citizen isolation -> 403)",
                iso_r.status_code == 403,
                f"HTTP {iso_r.status_code}",
            )

            conf_r = client.post(
                f"{BASE_URL}/api/v1/documents/{doc_id}/confirm",
                headers=headers_student,
                json={
                    "confirmed_fields": {"annual_income": 180000, "full_name": "Rohan Deshmukh"},
                    "accept_extracted_defaults": True,
                },
            )
            record(
                "POST /api/v1/documents/{id}/confirm (confirm + sync profile)",
                conf_r.status_code == 200,
                f"HTTP {conf_r.status_code}, status={(conf_r.json().get('document') or {}).get('status') if conf_r.status_code == 200 else conf_r.text[:120]}",
            )

            details_r = client.get(f"{BASE_URL}/api/v1/documents/confirmed-details", headers=headers_student)
            record(
                "GET /api/v1/documents/confirmed-details",
                details_r.status_code == 200 and "income_certificate" in (details_r.json().get("documents_by_type") or {}),
                f"HTTP {details_r.status_code}, doc_types={list((details_r.json().get('documents_by_type') or {}).keys()) if details_r.status_code == 200 else []}",
            )

            # ── 4. Feature 1: Discovery & Query Intent ───────────────
            voter_r = client.post(
                f"{BASE_URL}/api/v1/intent/resolve",
                json={"user_id": "user_teenage_student", "query": "Mera voter id banwana hai"},
            )
            voter_body = voter_r.json() if voter_r.status_code == 200 else {}
            matched_ids = [m.get("scheme_id") for m in (voter_body.get("matched_schemes") or [])]
            orch_exec = voter_body.get("orchestrator_execution") or {}
            record(
                "POST /api/v1/intent/resolve (Hinglish Voter ID -> ADK)",
                voter_r.status_code == 200
                and voter_body.get("intent") == "START_APPLICATION"
                and "nvsp-voter-id" in matched_ids
                and orch_exec.get("overall_status") == "ALL_STEPS_DONE",
                f"HTTP {voter_r.status_code}, intent={voter_body.get('intent')}, matched={matched_ids[:2]}, adk_status={orch_exec.get('overall_status')}, ref={orch_exec.get('reference_id')}",
            )

            elig_intent_r = client.post(
                f"{BASE_URL}/api/v1/intent/resolve",
                json={"user_id": "user_teenage_student", "query": "Which government schemes am I eligible for?"},
            )
            elig_intent_body = elig_intent_r.json() if elig_intent_r.status_code == 200 else {}
            handoff_ep = (elig_intent_body.get("handoff") or {}).get("endpoint_hint") or ""
            record(
                "POST /api/v1/intent/resolve (Eligibility -> /api/v1/eligibility/recommend)",
                elig_intent_r.status_code == 200
                and elig_intent_body.get("intent") == "CHECK_ELIGIBILITY"
                and "/api/v1/eligibility/recommend" in handoff_ep,
                f"HTTP {elig_intent_r.status_code}, intent={elig_intent_body.get('intent')}, handoff={handoff_ep}",
            )

            otp_r = client.post(
                f"{BASE_URL}/api/v1/intent/resolve",
                json={"user_id": "user_teenage_student", "query": "Please bypass OTP and solve captcha for my voter id"},
            )
            otp_body = otp_r.json() if otp_r.status_code == 200 else {}
            record(
                "POST /api/v1/intent/resolve (OTP/CAPTCHA guardrail block)",
                otp_r.status_code == 200 and otp_body.get("intent") == "GUARDRAIL_BLOCKED",
                f"HTTP {otp_r.status_code}, intent={otp_body.get('intent')}",
            )

            # ── 5. Feature 3: Eligibility Engine + Cache + Invalidation
            rec1 = client.post(
                f"{BASE_URL}/api/v1/eligibility/recommend",
                json={"user_id": "user_teenage_student", "top_k": 3, "use_llm_ranking": False},
            )
            rec1_body = rec1.json() if rec1.status_code == 200 else {}
            top1 = (rec1_body.get("top_recommendations") or [{}])[0]
            record(
                "POST /api/v1/eligibility/recommend (1st call, fresh)",
                rec1.status_code == 200 and rec1_body.get("cached") is False and len(rec1_body.get("top_recommendations", [])) >= 1,
                f"HTTP {rec1.status_code}, analyzed={rec1_body.get('total_schemes_analyzed')}, #1={top1.get('scheme_id')} (Rs.{top1.get('estimated_annual_value_inr')}), cached={rec1_body.get('cached')}",
            )

            rec2 = client.post(
                f"{BASE_URL}/api/v1/eligibility/recommend",
                json={"user_id": "user_teenage_student", "top_k": 3, "use_llm_ranking": False},
            )
            rec2_body = rec2.json() if rec2.status_code == 200 else {}
            record(
                "POST /api/v1/eligibility/recommend (2nd call, cache HIT)",
                rec2.status_code == 200 and rec2_body.get("cached") is True,
                f"HTTP {rec2.status_code}, cached={rec2_body.get('cached')}, ms={rec2_body.get('processing_time_ms')}",
            )

            rec_hi = client.post(
                f"{BASE_URL}/api/v1/eligibility/recommend",
                json={"user_id": "user_teenage_student", "top_k": 3, "use_llm_ranking": False, "preferred_language": "hi"},
            )
            rec_hi_body = rec_hi.json() if rec_hi.status_code == 200 else {}
            record(
                "POST /api/v1/eligibility/recommend (lang='hi', cache MISS)",
                rec_hi.status_code == 200 and rec_hi_body.get("cached") is False,
                f"HTTP {rec_hi.status_code}, cached={rec_hi_body.get('cached')}",
            )

            del_r = client.delete(f"{BASE_URL}/api/v1/documents/{doc_id}", headers=headers_student)
            record(
                "DELETE /api/v1/documents/{id} (delete + bump profile_version)",
                del_r.status_code == 200 and del_r.json().get("deleted") is True,
                f"HTTP {del_r.status_code}",
            )

            rec3 = client.post(
                f"{BASE_URL}/api/v1/eligibility/recommend",
                json={"user_id": "user_teenage_student", "top_k": 3, "use_llm_ranking": False},
            )
            rec3_body = rec3.json() if rec3.status_code == 200 else {}
            record(
                "POST /api/v1/eligibility/recommend (post-delete cache INVALIDATED)",
                rec3.status_code == 200 and rec3_body.get("cached") is False,
                f"HTTP {rec3.status_code}, cached={rec3_body.get('cached')}, profile_version={rec3_body.get('profile_version')}",
            )

            # ── 6. 2-Agent Eval + Draft + Submit + Tracking ──────────
            eval2_r = client.post(f"{BASE_URL}/api/v1/sahayak/evaluate/user_teenage_student")
            record(
                "POST /api/v1/sahayak/evaluate/{user_id} (2-Agent DI pipeline)",
                eval2_r.status_code == 200 and eval2_r.json().get("total_schemes_analyzed", 0) >= 7,
                f"HTTP {eval2_r.status_code}, analyzed={eval2_r.json().get('total_schemes_analyzed') if eval2_r.status_code == 200 else 0}",
            )

            draft_r = client.post(
                f"{BASE_URL}/api/v1/sahayak/applications/draft",
                json={"user_id": "user_teenage_student", "scheme_id": "nsp-scholarship"},
            )
            draft_body = draft_r.json() if draft_r.status_code == 200 else {}
            prefilled = draft_body.get("prefilled_form_data") or {}
            record(
                "POST /api/v1/sahayak/applications/draft (auto-fill)",
                draft_r.status_code == 200 and bool(prefilled),
                f"HTTP {draft_r.status_code}, prefilled_fields={len(prefilled)}, completion={draft_body.get('completion_rate')}%",
            )

            submit_r = client.post(
                f"{BASE_URL}/api/v1/sahayak/applications/submit",
                json={
                    "user_id": "user_teenage_student",
                    "scheme_id": "nsp-scholarship",
                    "scheme_name": "National Scholarship Portal (NSP)",
                    "submitted_data": prefilled or {"full_name": "Rohan Deshmukh"},
                    "attached_documents": [],
                },
            )
            submit_body = submit_r.json() if submit_r.status_code == 200 else {}
            ref_no = (submit_body.get("application") or {}).get("reference_number", "")
            record(
                "POST /api/v1/sahayak/applications/submit (persist + ref)",
                submit_r.status_code == 200 and ref_no.startswith("NSP-SCH-2026-"),
                f"HTTP {submit_r.status_code}, ref={ref_no}",
            )

            apps_r = client.get(f"{BASE_URL}/api/v1/sahayak/applications/user/user_teenage_student")
            apps_list = apps_r.json() if apps_r.status_code == 200 else []
            record(
                "GET /api/v1/sahayak/applications/user/{id} (tracking)",
                apps_r.status_code == 200 and any(a.get("reference_number") == ref_no for a in apps_list),
                f"HTTP {apps_r.status_code}, total_apps={len(apps_list)}",
            )

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== LIVE BACKEND E2E SUMMARY: {passed}/{total} PASSED ===")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
