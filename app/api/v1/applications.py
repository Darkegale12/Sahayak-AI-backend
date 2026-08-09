"""
Citizen AI Engine — Application Generation Endpoints.

Layer:
    Core → API → v1 → Applications

Endpoints:
    POST /api/v1/applications/prepare
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.applications import ApplicationDraft, ApplicationPrepareRequest, ApplicationPrepareResponse

applications_router = APIRouter(prefix="/applications", tags=["Application Orchestration"])


@applications_router.post("/prepare", response_model=ApplicationPrepareResponse)
async def prepare_application(request: ApplicationPrepareRequest) -> ApplicationPrepareResponse:
    """Prepare application preview draft from citizen profile & document data."""
    draft = ApplicationDraft(
        application_id=f"APP-{request.scheme_id}-001",
        scheme_id=request.scheme_id,
        scheme_name=f"Welfare Scheme {request.scheme_id}",
        is_complete=True,
        preview_summary="Application draft prepared. Citizen confirmation required before submission.",
    )
    return ApplicationPrepareResponse(draft=draft)
