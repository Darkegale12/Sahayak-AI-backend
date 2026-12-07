"""
Citizen AI Engine — Eligibility Service.

Layer:
    Core → Services → Eligibility

Responsibility:
    Business logic for deterministic single-scheme eligibility evaluation and
    multi-scheme top-benefit recommendations.
"""

from __future__ import annotations

import time
from typing import Optional

from app.agents.eligibility.agent import EligibilityAgent
from app.eligibility.engine import DeterministicEligibilityEngine
from app.eligibility.model_config import run_sync_in_thread
from app.eligibility.schemas import (
    RecommendationReportCard,
    RecommendationRequest,
)
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, EligibilityVerdict
from app.schemas.eligibility import (
    EligibilityRequest,
    EligibilityResponse,
    EligibilityResult,
    EligibilityRule,
)

logger = get_logger(__name__)


class EligibilityService:
    """Service for evaluating scheme eligibility and generating top-benefit recommendations."""

    def __init__(
        self,
        eligibility_agent: EligibilityAgent,
        recommendation_engine: Optional[DeterministicEligibilityEngine] = None,
    ) -> None:
        self._agent = eligibility_agent
        self._engine = recommendation_engine or DeterministicEligibilityEngine()

    async def evaluate_eligibility(self, request: EligibilityRequest) -> EligibilityResponse:
        """Evaluate single-scheme deterministic eligibility."""
        t0 = time.perf_counter()
        context = AgentContext()
        result = await self._agent.execute(
            {
                "scheme_id": request.scheme_id,
                "citizen_data": request.citizen_data,
                "documents": request.documents,
            },
            context,
        )

        res_data = result.output_data
        raw_rules = res_data.get("rules_evaluated", [])
        rules = [EligibilityRule.model_validate(r) for r in raw_rules]

        raw_verdict = res_data.get("verdict")
        verdict = (
            raw_verdict
            if isinstance(raw_verdict, EligibilityVerdict)
            else EligibilityVerdict(raw_verdict or EligibilityVerdict.INSUFFICIENT_INFORMATION)
        )
        elig_result = EligibilityResult(
            scheme_id=res_data.get("scheme_id", request.scheme_id),
            scheme_name=res_data.get("scheme_name", f"Scheme {request.scheme_id}"),
            verdict=verdict,
            rules_evaluated=rules,
            rules_passed=res_data.get("rules_passed", 0),
            rules_failed=res_data.get("rules_failed", 0),
            rules_unknown=res_data.get("rules_unknown", 0),
            missing_information=res_data.get("missing_information", []),
            missing_documents=res_data.get("missing_documents", []),
            explanation=result.explanation,
            confidence=res_data.get("confidence"),
            source=res_data.get("source"),
        )

        return EligibilityResponse(
            result=elig_result,
            processing_time_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    async def recommend_top_benefits(
        self, request: RecommendationRequest
    ) -> RecommendationReportCard:
        """Run full deterministic rule-tree + Gemini top-benefit recommendation pipeline."""
        return await run_sync_in_thread(self._engine.recommend, request)
