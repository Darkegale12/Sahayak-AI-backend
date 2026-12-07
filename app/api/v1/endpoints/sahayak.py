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
from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel, Field

from app.api.deps import get_eligibility_engine
from app.agents.sahayak_agents import (
    run_sahayak_application_generator,
    run_sahayak_two_agent_pipeline,
)
from app.eligibility.engine import CitizenNotFoundError, DeterministicEligibilityEngine
from app.eligibility.schemas import RecommendationReportCard, RecommendationRequest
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

@router.post("/seed", summary="Seed MongoDB with Test Citizen Profiles, Declarative Schemes & Synced Scholarships")
def seed_database(include_scholarships: bool = True) -> Dict[str, Any]:
    """Seeds test citizen profiles, 4 base schemes, and optionally syncs Feature 4 scholarships into MongoDB."""
    mongo = get_mongo_manager()
    result = mongo.seed_database()
    if include_scholarships:
        try:
            from app.db.connection import MongoDatabaseConnection
            from app.db.seed_scholarships import (
                seed_scholarships_and_fields,
                sync_scholarships_to_declarative_schemes,
            )

            conn = MongoDatabaseConnection(allow_in_memory_fallback=True)
            seed_scholarships_and_fields(conn)
            synced_ids = sync_scholarships_to_declarative_schemes(conn, mongo)
            result["synced_scholarship_scheme_ids"] = synced_ids
        except Exception as exc:
            logger.warning(f"Scholarship DB sync skipped during seed: {exc}")
            result["synced_scholarship_scheme_ids"] = []
    return result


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

@router.post("/evaluate", response_model=RecommendationReportCard, summary="Run Deterministic Eligibility & Top-Benefit Recommendation")
def recommend_citizen_schemes(
    req: RecommendationRequest,
    engine: DeterministicEligibilityEngine = Depends(get_eligibility_engine),
) -> RecommendationReportCard:
    """Evaluates citizen profile/vault facts against deterministic scheme rules and ranks top 2-3 high-value schemes."""
    try:
        return engine.recommend(req)
    except CitizenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/evaluate/{user_id}", summary="Evaluate User Eligibility via 2-Agent Pipeline")
def evaluate_user_eligibility(
    user_id: str,
    engine: DeterministicEligibilityEngine = Depends(get_eligibility_engine),
) -> Dict[str, Any]:
    """Triggers DocumentProfileAgent -> SchemeEligibilityAgent handoff pipeline."""
    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found in MongoDB.")

    eval_result = run_sahayak_two_agent_pipeline(profile, engine=engine)
    return eval_result.model_dump()


@router.post("/eligibility/reason/{user_id}", summary="Run Step-by-Step AI Reasoning with Qwen 3:8B")
def reason_user_eligibility(user_id: str) -> Dict[str, Any]:
    """Runs deterministic rule evaluation + local Qwen 3:8B (Ollama) chain-of-thought proofs."""
    from app.agents.sahayak_agents import DocumentProfileAgent, SchemeEligibilityAgent
    from app.eligibility.fact_normalizer import normalize_citizen_facts
    from app.eligibility.rule_engine import DeterministicRuleEvaluator
    from app.eligibility.schemas import EligibilityVerdict

    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found in MongoDB.")

    agent1 = DocumentProfileAgent()
    agent2 = SchemeEligibilityAgent()
    context = agent1.process_citizen_data(profile)
    facts = normalize_citizen_facts(raw_profile=profile)
    evaluator = DeterministicRuleEvaluator()
    schemes = mongo.get_all_schemes()

    results = []
    for s in schemes:
        ev = evaluator.evaluate_scheme(s, facts)
        qwen_res = agent2.reason_with_qwen(context, s)
        results.append({
            "scheme_id": s.get("scheme_id"),
            "name": s.get("name"),
            "category": s.get("category"),
            "department": s.get("department"),
            "benefits": s.get("benefits", []),
            "required_documents": [d.get("doc_type") if isinstance(d, dict) else d for d in s.get("required_documents", [])],
            "official_steps": s.get("official_steps", []),
            "reasoning_proof": qwen_res.get("reasoning", ""),
            "model_engine": qwen_res.get("model", "qwen3:8b"),
            "verdict": ev.verdict.value,
            "match_score": ev.match_score,
            "is_eligible": ev.verdict == EligibilityVerdict.LIKELY_ELIGIBLE,
            "failed_rules": [f.reason for f in ev.failed_rules],
        })

    logger.info(f"🧠 [Eligibility Reasoning Engine] Evaluated {len(results)} target schemas with Qwen 3:8B for user '{user_id}'")
    return {
        "user_id": user_id,
        "applicant_name": context.name,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model_used": "qwen3:8b (Local Ollama Engine)",
        "schemes": results,
    }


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
        "what_is_happening": "Application submitted officially. Departmental verification and document scrutiny in progress.",
        "notification": {
            "title": "Application Submitted",
            "message": f"Your application for '{req.scheme_name}' was submitted with Reference ID: {ref_number}.",
            "timestamp": now_iso,
            "status": "unread",
        },
        "agent_run_info": {
            "agent_name": "PortalSubmissionAgent",
            "executed_at": now_iso,
            "user_id": req.user_id,
            "scheme_id": req.scheme_id,
            "status": "Success",
        },
        "timeline": timeline,
        "submitted_at": now_iso,
        "last_updated": now_iso,
    }

    logger.info(f"📮 [Agent Run Info] Application submitted: Ref={ref_number} User={req.user_id} Scheme='{req.scheme_name}' at {now_iso}")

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
