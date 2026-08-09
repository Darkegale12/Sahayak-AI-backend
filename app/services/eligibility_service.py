"""
Citizen AI Engine — Eligibility Service.

Layer:
    Core → Services → Eligibility

Responsibility:
    Business logic for evaluating scheme eligibility rules.
"""

from __future__ import annotations

from typing import Any

from app.agents.eligibility.agent import EligibilityAgent
from app.observability.logging import get_logger
from app.schemas.common import AgentContext
from app.schemas.eligibility import EligibilityRequest, EligibilityResponse, EligibilityResult

logger = get_logger(__name__)


class EligibilityService:
    """Service for evaluating scheme eligibility."""

    def __init__(self, eligibility_agent: EligibilityAgent) -> None:
        self._agent = eligibility_agent

    async def evaluate_eligibility(self, request: EligibilityRequest) -> EligibilityResponse:
        """Evaluate scheme eligibility."""
        context = AgentContext()
        result = await self._agent.execute(
            {"scheme_id": request.scheme_id, "citizen_data": request.citizen_data},
            context,
        )

        res_data = result.output_data
        elig_result = EligibilityResult(
            scheme_id=request.scheme_id,
            scheme_name=f"Scheme {request.scheme_id}",
            verdict=res_data.get("verdict"),
            explanation=result.explanation,
        )

        return EligibilityResponse(result=elig_result)
