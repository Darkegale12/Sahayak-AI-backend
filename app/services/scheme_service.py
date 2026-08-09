"""
Citizen AI Engine — Scheme Service.

Layer:
    Core → Services → Scheme

Responsibility:
    Business logic for welfare scheme search and recommendation.
"""

from __future__ import annotations

from typing import Any

from app.agents.scheme.agent import SchemeRecommendationAgent
from app.observability.logging import get_logger
from app.schemas.common import AgentContext
from app.schemas.schemes import SchemeRecommendation, SchemeSearchRequest, SchemeSearchResponse

logger = get_logger(__name__)


class SchemeService:
    """Service wrapping scheme discovery operations."""

    def __init__(self, scheme_agent: SchemeRecommendationAgent) -> None:
        self._agent = scheme_agent

    async def search_schemes(self, request: SchemeSearchRequest) -> SchemeSearchResponse:
        """Search and rank schemes."""
        context = AgentContext()
        result = await self._agent.execute({"query": request.query}, context)

        raw_recs = result.output_data.get("recommendations", [])
        recommendations = []
        for r in raw_recs:
            recommendations.append(
                SchemeRecommendation(
                    scheme_id=r.get("scheme_id", "SCHEME-001"),
                    name=r.get("scheme_name", "Public Welfare Scheme"),
                    relevance_score=r.get("score", 0.9),
                    source=r.get("source_url", "https://india.gov.in"),
                    explanation=f"Matches query context with score {r.get('score', 0.9):.2f}",
                )
            )

        return SchemeSearchResponse(
            query=request.query,
            schemes=recommendations,
            total_found=len(recommendations),
            sources_consulted=result.sources,
        )
