"""
Citizen AI Engine — Eligibility Agent.

Layer:
    Core → Agents → Eligibility

Responsibility:
    Evaluates scheme eligibility by combining deterministic business rule evaluation with LLM explanations.
    Must return verdicts: LIKELY_ELIGIBLE, NOT_ELIGIBLE, INSUFFICIENT_INFORMATION, or REQUIRES_HUMAN_REVIEW.
    The LLM is NOT the sole decision maker.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, EligibilityVerdict, TaskStatus

logger = get_logger(__name__)


class EligibilityAgent(BaseAgent):
    """Specialized agent for evaluating scheme eligibility rules and generating explanations."""

    def __init__(self) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.ELIGIBILITY,
                description="Eligibility Evaluation Agent",
                system_instruction="Evaluate deterministic eligibility rules and explain results.",
            )
        )

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        scheme_id = task_input.get("scheme_id", "SCHEME-001")
        citizen_data = task_input.get("citizen_data", {})

        logger.info("eligibility_evaluation_started", scheme_id=scheme_id)

        # Deterministic Rule Evaluation Stub
        income = citizen_data.get("annual_income", 0)
        max_income_limit = 250000

        if not citizen_data:
            verdict = EligibilityVerdict.INSUFFICIENT_INFORMATION
            explanation = "Missing required citizen profile data (annual income, category) to evaluate eligibility."
        elif income <= max_income_limit:
            verdict = EligibilityVerdict.LIKELY_ELIGIBLE
            explanation = f"Citizen income ({income}) satisfies the scheme income threshold (<= {max_income_limit})."
        else:
            verdict = EligibilityVerdict.NOT_ELIGIBLE
            explanation = f"Citizen income ({income}) exceeds maximum allowed threshold ({max_income_limit})."

        return AgentResult(
            task_id=task_input.get("task_id", "task-elig-1"),
            agent=AgentName.ELIGIBILITY,
            status=TaskStatus.COMPLETED,
            output_data={
                "scheme_id": scheme_id,
                "verdict": verdict,
                "income_evaluated": income,
            },
            explanation=explanation,
        )
