"""
Sahayak AI Engine — Edge Case & Resilience Test Suite.

Edge Cases Tested:
1. Non-existent User ID: Requesting eligibility / draft for unknown user (expects 404).
2. Non-existent Scheme ID: Requesting draft for unknown scheme (expects 404).
3. Under-age Citizen applying for Voter ID (16 y/o applying for NVSP Form 6 - must reject/score 0).
4. Non-student Citizen applying for NSP Scholarship (Farmer applying for College scholarship - must not qualify).
5. Incomplete / Barebones Profile: User with zero documents and no income (must not crash, handles gracefully).
6. High Income Citizen applying for PM-Kisan / Ayushman Bharat (Income > 10 Lakhs - must fail income threshold).
7. End-to-End Submission & Retrieval Lifecycle: Draft -> Submit -> Fetch by User -> Fetch by Application ID.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient
from app.main import app
from app.integrations.mongodb import get_mongo_manager
from app.agents.sahayak_agents import (
    run_sahayak_two_agent_pipeline,
    run_sahayak_application_generator,
)


def run_all_edge_case_tests() -> None:
    print("\n=======================================================")
    print("      SAHAYAK AI ENGINE -- EDGE CASE TEST SUITE         ")
    print("=======================================================\n")

    mongo = get_mongo_manager()
    mongo.seed_database()
    client = TestClient(app)

    # ── Test 1: Non-existent User ID (404 Handling) ─────────────
    print("[TEST 1] Querying unknown user profile...")
    resp = client.get("/api/v1/sahayak/users/unknown_user_999")
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
    print("  [PASS] API returned 404 for unknown user.\n")

    # ── Test 2: Non-existent Scheme ID (404 Handling) ───────────
    print("[TEST 2] Requesting draft for unknown scheme ID...")
    resp = client.post(
        "/api/v1/sahayak/applications/draft",
        json={"user_id": "user_teenage_student", "scheme_id": "fake_scheme_xyz"},
    )
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
    print("  [PASS] API returned 404 for non-existent scheme.\n")

    # ── Test 3: Under-age applicant for Voter ID (<18 years) ─────
    print("[TEST 3] Under-age citizen (16 years old) applying for NVSP Voter ID...")
    underage_profile = {
        "user_id": "user_underage",
        "name": "Kavita Verma",
        "gender": "Female",
        "age": 16,
        "occupation": "High School Student",
        "location": {"state": "Delhi", "district": "New Delhi"},
        "financials": {"annual_income": 50000, "category": "General"},
        "documents": [],
    }
    underage_eval = run_sahayak_two_agent_pipeline(underage_profile)
    voter_schemes = [s for s in underage_eval.top_recommended_schemes if s.scheme_id == "nvsp-voter-id"]
    assert len(voter_schemes) == 0, "Error: Underage applicant was approved for Voter ID!"
    print("  [PASS] Underage citizen was correctly excluded from NVSP Voter ID (Age: 16 < 18).\n")

    # ── Test 4: Farmer applying for Student Scholarship ─────────
    print("[TEST 4] Non-student (42 y/o Farmer) applying for NSP Student Scholarship...")
    farmer_profile = mongo.get_user_profile("user_male_farmer")
    assert farmer_profile is not None
    farmer_eval = run_sahayak_two_agent_pipeline(farmer_profile)
    student_schemes = [s for s in farmer_eval.top_recommended_schemes if s.scheme_id == "nsp-scholarship"]
    assert len(student_schemes) == 0, "Error: Farmer was recommended a student college scholarship!"
    print("  [PASS] Non-student was correctly excluded from NSP Scholarship.\n")

    # ── Test 5: Incomplete / Barebones Profile (Zero docs) ──────
    print("[TEST 5] Incomplete profile with zero documents & missing fields...")
    bare_profile = {
        "user_id": "barebones_user",
        "name": "Anonymous Citizen",
        "gender": "Other",
        "age": 22,
        "occupation": "Unemployed",
        "location": {},
        "financials": {},
        "documents": [],
    }
    bare_eval = run_sahayak_two_agent_pipeline(bare_profile)
    assert bare_eval.eligible_schemes_count >= 1  # Eligible for Voter ID because age >= 18
    # Test form auto-fill with zero documents - should not crash, uses smart fallbacks
    voter_scheme = mongo.get_scheme_by_id("nvsp-voter-id")
    assert voter_scheme is not None
    bare_draft = run_sahayak_application_generator(bare_profile, voter_scheme)
    assert bare_draft.completion_rate > 0
    print(f"  [PASS] Agent handled empty document set gracefully without crashing. Draft generated with {bare_draft.filled_fields}/{bare_draft.total_fields} fields.\n")

    # ── Test 6: High Income Citizen (> 10 Lakhs) for PM-KISAN ───
    print("[TEST 6] High income citizen (Rs. 15 Lakhs) evaluating PM-KISAN / BPL...")
    rich_profile = {
        "user_id": "user_rich_taxpayer",
        "name": "Vikram Singhania",
        "gender": "Male",
        "age": 45,
        "occupation": "Business Executive",
        "location": {"state": "Maharashtra", "district": "Mumbai"},
        "financials": {"annual_income": 1500000, "category": "General", "tax_filer": True, "land_holding_acres": 0.0},
        "documents": [],
    }
    rich_eval = run_sahayak_two_agent_pipeline(rich_profile)
    kisan_matches = [s for s in rich_eval.top_recommended_schemes if s.scheme_id == "pm-kisan"]
    pmjay_matches = [s for s in rich_eval.top_recommended_schemes if s.scheme_id == "pm-jay"]
    assert len(kisan_matches) == 0, "Error: Landless rich citizen matched PM-Kisan!"
    assert len(pmjay_matches) == 0, "Error: High income citizen matched Ayushman Bharat!"
    print("  [PASS] High income taxpayer correctly excluded from welfare subsidy schemes.\n")

    # ── Test 7: Full Application Submission & Retrieval Cycle ───
    print("[TEST 7] Testing Submission & Retrieval Lifecycle via REST API...")
    # Step A: Draft creation
    draft_resp = client.post(
        "/api/v1/sahayak/applications/draft",
        json={"user_id": "user_teenage_student", "scheme_id": "nvsp-voter-id"},
    )
    assert draft_resp.status_code == 200
    draft_data = draft_resp.json()
    assert draft_data["completion_rate"] == 100

    # Step B: Submission
    submit_resp = client.post(
        "/api/v1/sahayak/applications/submit",
        json={
            "user_id": "user_teenage_student",
            "scheme_id": "nvsp-voter-id",
            "scheme_name": "NVSP Form 6 Voter Card",
            "submitted_data": draft_data["prefilled_form_data"],
            "attached_documents": draft_data["attached_documents"],
        },
    )
    assert submit_resp.status_code == 200
    submitted_app = submit_resp.json()["application"]
    app_id = submitted_app["application_id"]
    ref_no = submitted_app["reference_number"]
    assert ref_no.startswith("ECI-VOT-2026-")

    # Step C: Fetch by User
    user_apps_resp = client.get("/api/v1/sahayak/applications/user/user_teenage_student")
    assert user_apps_resp.status_code == 200
    user_apps = user_apps_resp.json()
    matching = [a for a in user_apps if a["application_id"] == app_id]
    assert len(matching) == 1

    # Step D: Fetch single application by ID
    single_app_resp = client.get(f"/api/v1/sahayak/applications/{app_id}")
    assert single_app_resp.status_code == 200
    assert single_app_resp.json()["reference_number"] == ref_no
    print(f"  [PASS] Lifecycle complete! Reference Assigned: {ref_no}, Retrieved from DB successfully.\n")

    # ── Test 8: CORS Middleware Verification ─────────────────────
    print("[TEST 8] Checking CORS options header for frontend connectivity...")
    cors_resp = client.options(
        "/api/v1/sahayak/schemes",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert cors_resp.status_code == 200
    print("  [PASS] CORS pre-flight accepted for localhost:5173.\n")

    print("=======================================================")
    print("    ALL 8 EDGE CASE & RESILIENCE TESTS PASSED 100%!     ")
    print("=======================================================\n")


if __name__ == "__main__":
    run_all_edge_case_tests()
