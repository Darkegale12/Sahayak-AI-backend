"""
Citizen AI Engine — Eligibility Reasoning Endpoints.

Layer:
    Core → API → v1 → Eligibility

Endpoints:
    POST /api/v1/eligibility/evaluate
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_eligibility_service
from app.schemas.eligibility import EligibilityRequest, EligibilityResponse
from app.services.eligibility_service import EligibilityService

eligibility_router = APIRouter(prefix="/eligibility", tags=["Eligibility Reasoning"])


@eligibility_router.post("/evaluate", response_model=EligibilityResponse)
async def evaluate_eligibility(
    request: EligibilityRequest,
    service: EligibilityService = Depends(get_eligibility_service),
) -> EligibilityResponse:
    """Evaluate deterministic eligibility rules and generate advisory explanation."""
    return await service.evaluate_eligibility(request)
