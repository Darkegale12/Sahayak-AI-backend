"""
Citizen AI Engine — Health Check Endpoints.

Layer:
    Core → API → v1 → Health

Endpoints:
    GET /health
    GET /liveness
    GET /readiness
"""

from __future__ import annotations

from fastapi import APIRouter, status

health_router = APIRouter(tags=["Health"])


@health_router.get("/health", status_code=status.HTTP_200_OK)
async def health_check() -> dict[str, str]:
    """Overall system health status."""
    return {"status": "ok", "service": "citizen-ai-engine"}


@health_router.get("/liveness", status_code=status.HTTP_200_OK)
async def liveness_check() -> dict[str, str]:
    """Liveness probe for container orchestrators."""
    return {"status": "alive"}


@health_router.get("/readiness", status_code=status.HTTP_200_OK)
async def readiness_check() -> dict[str, str]:
    """Readiness probe indicating if AI Engine can serve traffic."""
    return {"status": "ready"}
