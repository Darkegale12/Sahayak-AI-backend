"""
Sahayak AI Engine — REST API Endpoints for Citizen Profile & 2-Agent Evaluation.

Endpoints:
- POST /api/v1/sahayak/seed           : Seeds 3 test users in MongoDB (localhost:27017, DB: BE Project Sahayak AI User Information DB)
- GET  /api/v1/sahayak/users          : Lists all test users stored in MongoDB
- GET  /api/v1/sahayak/users/{id}     : Fetches individual user profile & documents
- POST /api/v1/sahayak/evaluate/{id}  : Triggers 2-agent communication pipeline and returns concise scheme eligibility report
"""

from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

from app.agents.sahayak_agents import run_sahayak_two_agent_pipeline
from app.integrations.mongodb import get_mongo_manager

router = APIRouter(prefix="/sahayak", tags=["Sahayak Multi-Agent Engine"])


@router.post("/seed", summary="Seed MongoDB with 3 Test Citizen Profiles")
def seed_database() -> Dict[str, Any]:
    """Seeds 3 sample citizen profiles (Male Farmer, Female Artisan, Teenage Student) into MongoDB."""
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


@router.post("/evaluate/{user_id}", summary="Evaluate User Eligibility via 2-Agent Pipeline")
def evaluate_user_eligibility(user_id: str) -> Dict[str, Any]:
    """Triggers DocumentProfileAgent (Agent 1) -> SchemeEligibilityAgent (Agent 2) communication pipeline.

    Reads citizen documents & profile from MongoDB, computes prioritized scheme eligibility,
    and returns a concise summary.
    """
    mongo = get_mongo_manager()
    profile = mongo.get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found in MongoDB.")

    eval_result = run_sahayak_two_agent_pipeline(profile)
    return eval_result.model_dump()
