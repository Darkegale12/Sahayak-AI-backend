"""
Citizen AI Engine — Eligibility Reasoning & Top-Benefit Recommendation Endpoints.

Layer:
    Core → API → v1 → Eligibility

Endpoints:
    POST /api/v1/eligibility/evaluate                (single-scheme deterministic evaluation)
    POST /api/v1/eligibility/recommend               (multi-scheme deterministic + Gemini top 2-3 ranker)
    GET  /api/v1/eligibility/recommendations/{uid}   (saved recommendation report-card history)
    GET  /api/v1/eligibility/model-info              (active centralized model configuration)
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_eligibility_engine, get_eligibility_service
from app.eligibility.engine import CitizenNotFoundError, DeterministicEligibilityEngine
from app.eligibility.model_config import EligibilityModelAdapter
from app.eligibility.schemas import RecommendationReportCard, RecommendationRequest
from app.schemas.eligibility import EligibilityRequest, EligibilityResponse
from app.services.eligibility_service import EligibilityService

eligibility_router = APIRouter(prefix="/eligibility", tags=["Eligibility Reasoning"])


@eligibility_router.post("/evaluate", response_model=EligibilityResponse)
async def evaluate_eligibility(
    request: EligibilityRequest,
    service: EligibilityService = Depends(get_eligibility_service),
) -> EligibilityResponse:
    """Evaluate deterministic eligibility rules and generate advisory explanation."""
    try:
        return await service.evaluate_eligibility(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@eligibility_router.post(
    "/recommend",
    response_model=RecommendationReportCard,
    summary="Deterministic Eligibility + Top 2-3 Highest-Benefit Recommendation Engine",
)
async def recommend_eligible_schemes(
    request: RecommendationRequest,
    service: EligibilityService = Depends(get_eligibility_service),
) -> RecommendationReportCard:
    """
    Evaluate all active schemes deterministically against citizen profile & vault documents,
    rank top 2-3 highest-rupee-value schemes, and return rationale + missing-doc gaps.
    """
    try:
        return await service.recommend_top_benefits(request)
    except CitizenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@eligibility_router.get(
    "/recommendations/{user_id}",
    summary="Get Saved Recommendation Report Cards for a Citizen",
)
def get_saved_recommendations(
    user_id: str,
    limit: int = Query(default=10, ge=1, le=50),
    engine: DeterministicEligibilityEngine = Depends(get_eligibility_engine),
) -> Dict[str, Any]:
    """Fetch stored recommendation history from MongoDB `recommendations` collection."""
    items = engine.get_history(user_id=user_id, limit=limit)
    return {
        "user_id": user_id,
        "count": len(items),
        "recommendations": items,
    }


@eligibility_router.get(
    "/model-info",
    summary="Inspect Active Centralized Eligibility Ranking Model Configuration",
)
def get_eligibility_model_info() -> Dict[str, Any]:
    """Return active model ID, provider, and free-tier status without exposing secrets."""
    info = EligibilityModelAdapter().get_info()
    return {
        "model_id": info.model_id,
        "provider": info.provider,
        "model_name": info.model_name,
        "configured": info.configured,
        "free_tier_mode": info.free_tier_mode,
    }
