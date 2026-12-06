"""
Citizen AI Engine — API v1 Master Router.

Layer:
    Core → API → v1

Responsibility:
    Aggregates all sub-routers under `/api/v1` URL prefix.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.ai import ai_router
from app.api.v1.applications import applications_router
from app.api.v1.documents import documents_router
from app.api.v1.eligibility import eligibility_router
from app.api.v1.endpoints.sahayak import router as sahayak_router
from app.api.v1.endpoints.digilocker import router as digilocker_router
from app.api.v1.endpoints.discovery_intent import router as discovery_intent_router
from app.api.v1.health import health_router
from app.api.v1.schemes import schemes_router

api_v1_router = APIRouter(prefix="/api/v1")

# Mount sub-routers
api_v1_router.include_router(health_router)
api_v1_router.include_router(sahayak_router)
api_v1_router.include_router(digilocker_router)
api_v1_router.include_router(discovery_intent_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(schemes_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(eligibility_router)
api_v1_router.include_router(applications_router)
