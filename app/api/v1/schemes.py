"""
Citizen AI Engine — Scheme Recommendation Endpoints.

Layer:
    Core → API → v1 → Schemes

Endpoints:
    POST /api/v1/schemes/search
    POST /api/v1/schemes/recommend
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_scheme_service
from app.schemas.schemes import SchemeSearchRequest, SchemeSearchResponse
from app.services.scheme_service import SchemeService

schemes_router = APIRouter(prefix="/schemes", tags=["Welfare Schemes"])


@schemes_router.post("/search", response_model=SchemeSearchResponse)
async def search_schemes(
    request: SchemeSearchRequest,
    service: SchemeService = Depends(get_scheme_service),
) -> SchemeSearchResponse:
    """Semantic vector search and discovery for public welfare schemes."""
    return await service.search_schemes(request)


@schemes_router.post("/recommend", response_model=SchemeSearchResponse)
async def recommend_schemes(
    request: SchemeSearchRequest,
    service: SchemeService = Depends(get_scheme_service),
) -> SchemeSearchResponse:
    """Personalized scheme recommendations for citizen profile."""
    return await service.search_schemes(request)
