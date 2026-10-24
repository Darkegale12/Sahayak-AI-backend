"""
Sahayak AI Engine — Master REST API Endpoints.

Endpoints:
- POST /api/v1/sahayak/seed               : Seeds 3 test users and 4 declarative schemes in MongoDB
- GET  /api/v1/sahayak/users              : Lists all users
- GET  /api/v1/sahayak/users/{id}         : Gets single user profile
- GET  /api/v1/sahayak/schemes            : Lists all declarative schemes (scales to 5,200+)
- GET  /api/v1/sahayak/schemes/{id}       : Gets scheme details & dynamic form schema
- POST /api/v1/sahayak/evaluate/{id}      : Runs 2-agent eligibility evaluation
- POST /api/v1/sahayak/applications/draft : 100% agent auto-filled application draft
- POST /api/v1/sahayak/applications/submit: Submits completed application to MongoDB
- GET  /api/v1/sahayak/applications/user/{id}: Lists citizen's active applications & timeline
"""

from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.sahayak_agents import (
    run_sahayak_application_generator,
    run_sahayak_two_agent_pipeline,
)
from app.integrations.mongodb import get_mongo_manager

router = APIRouter(prefix="/sahayak", tags=["Sahayak Multi-Agent Engine"])


class DraftApplicationRequest(BaseModel):
    user_id: str
    scheme_id: str


class SubmitApplicationRequest(BaseModel):
    user_id: str
    scheme_id: str
    scheme_name: str
    submitted_data: Dict[str, Any]
    attached_documents: List[Dict[str, Any]] = Field(default_factory=list)


# ── Database Seeding & User Endpoints ───────────────────────────

@router.post("/seed", summary="Seed MongoDB with 3 Test Citizen Profiles & 4 Declarative Schemes")
def seed_database() -> Dict[str, Any]:
    """Seeds test citizen profiles (Male Farmer, Female Artisan, Teenage Student) and schemes into MongoDB."""
    mongo = get_mongo_manager()
    return mongo.seed_database()


@router.get("/users", summary="List All Test Users in MongoDB")
def get_all_users() -> List[Dict[str, Any]]:
    """Returns list of user profiles from MongoDB."""
    mongo = get_mongo_manager()
    return mongo.get_all_users()


@router.get("/users/{user_id}", summary="Get Single User Profile from MongoDB")
def get_user_by_id(user_id: str) -> Dict[str, Any]:
    """Fetches user profile by user_id."""
    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found in MongoDB.")
    return profile


# ── Schemes Catalog Endpoints (Scalable to 5,200+) ──────────────

@router.get("/schemes", summary="List All Declarative Government Schemes")
def get_all_schemes() -> List[Dict[str, Any]]:
    """Returns all available schemes including NVSP Voter ID, NSP Scholarship, PM-Kisan, and PM Vishwakarma."""
    mongo = get_mongo_manager()
    return mongo.get_all_schemes()


@router.get("/schemes/{scheme_id}", summary="Get Detailed Scheme Definition & Form Schema")
def get_scheme_by_id(scheme_id: str) -> Dict[str, Any]:
    """Fetches single scheme definition including criteria and dynamic form_schema."""
    mongo = get_mongo_manager()
    scheme = mongo.get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail=f"Scheme '{scheme_id}' not found.")
    return scheme


# ── Eligibility Reasoning Endpoint ─────────────────────────────

@router.post("/evaluate/{user_id}", summary="Evaluate User Eligibility via 2-Agent Pipeline")
def evaluate_user_eligibility(user_id: str) -> Dict[str, Any]:
    """Triggers DocumentProfileAgent -> SchemeEligibilityAgent handoff pipeline."""
    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found in MongoDB.")

    eval_result = run_sahayak_two_agent_pipeline(profile)
    return eval_result.model_dump()


# ── 100% Agent Auto-Fill & Application Submission Endpoints ─────

@router.post("/applications/draft", summary="Generate 100% Auto-Filled Application Draft via Agent 2")
def create_application_draft(req: DraftApplicationRequest) -> Dict[str, Any]:
    """Agent 1 reads verified documents; Agent 2 maps all facts to 100% of scheme fields with zero manual typing required."""
    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(req.user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{req.user_id}' not found.")

    scheme = mongo.get_scheme_by_id(req.scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail=f"Scheme '{req.scheme_id}' not found.")

    draft_result = run_sahayak_application_generator(profile, scheme)
    return draft_result.model_dump()


@router.post("/applications/submit", summary="Submit Application & Assign Official Reference Number")
def submit_application(req: SubmitApplicationRequest) -> Dict[str, Any]:
    """Persists citizen application to MongoDB and generates official Reference ID & Tracking Timeline."""
    mongo = get_mongo_manager()

    prefix_map = {
        "nvsp-voter-id": "ECI-VOT",
        "nsp-scholarship": "NSP-SCH",
        "pm-kisan": "PMK-AGR",
        "pm-vishwakarma": "PMV-MSME",
    }
    prefix = prefix_map.get(req.scheme_id, "SHY-APP")
    ref_number = f"{prefix}-2026-{random.randint(10000, 99999)}"
    app_id = f"app-{random.randint(100, 999)}"

    now_iso = datetime.now(timezone.utc).isoformat()

    timeline = [
        {"title": "Application Draft Created", "date": now_iso, "done": True, "note": "Auto-filled by Sahayak AI Agent"},
        {"title": "Submitted Online", "date": now_iso, "done": True, "active": True, "note": f"Submitted with Ref: {ref_number}"},
        {"title": "Departmental Document Verification", "date": None, "done": False, "note": "Pending Field Officer / ECI verification"},
        {"title": "Beneficiary Approval & Sanction", "date": None, "done": False, "note": "Final sanction pending"},
    ]

    record = {
        "application_id": app_id,
        "reference_number": ref_number,
        "user_id": req.user_id,
        "scheme_id": req.scheme_id,
        "scheme_name": req.scheme_name,
        "status": "Submitted",
        "submitted_data": req.submitted_data,
        "attached_documents": req.attached_documents,
        "timeline": timeline,
        "submitted_at": now_iso,
        "last_updated": now_iso,
    }

    saved = mongo.save_application(record)
    return {
        "status": "success",
        "message": f"Application for '{req.scheme_name}' submitted successfully!",
        "application": saved,
    }


@router.get("/applications/user/{user_id}", summary="Get All Applications for a Citizen")
def get_user_applications(user_id: str) -> List[Dict[str, Any]]:
    """Returns all submitted and active applications for a citizen."""
    mongo = get_mongo_manager()
    return mongo.get_user_applications(user_id)


@router.get("/applications/{application_id}", summary="Get Specific Application by ID")
def get_application_by_id(application_id: str) -> Dict[str, Any]:
    """Fetches details & live timeline for a single application."""
    mongo = get_mongo_manager()
    app_record = mongo.get_application_by_id(application_id)
    if not app_record:
        raise HTTPException(status_code=404, detail=f"Application '{application_id}' not found.")
    return app_record
