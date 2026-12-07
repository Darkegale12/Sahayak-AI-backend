"""
Citizen AI Engine — Eligibility Agent.

Layer:
    Core → Agents → Eligibility

Responsibility:
    Evaluates scheme eligibility deterministically using `DeterministicRuleEvaluator`
    and normalized citizen/vault facts, returning structured rules trace, missing info,
    missing documents, and grounded explanation.
    Verdicts are strictly one of: LIKELY_ELIGIBLE, NOT_ELIGIBLE,
    INSUFFICIENT_INFORMATION, or REQUIRES_HUMAN_REVIEW.
"""

from __future__ import annotations

from typing import Any, Optional

from app.agents.base import BaseAgent, BaseAgentConfig
from app.eligibility.fact_normalizer import normalize_citizen_facts
from app.eligibility.rule_engine import DeterministicRuleEvaluator
from app.integrations.mongodb import MongoDBManager, get_mongo_manager
from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult, EligibilityVerdict, TaskStatus
from app.schemas.eligibility import EligibilityRule

logger = get_logger(__name__)

_DEFAULT_BASELINE_SCHEME = {
    "scheme_id": "DEFAULT-BASELINE",
    "name": "Welfare Scheme Baseline",
    "rules": {
        "all": [
            {
                "rule_id": "baseline_income_cap",
                "field": "annual_income_inr",
                "op": "lte",
                "value": 250000,
                "label": "Annual income <= Rs. 2,50,000",
            }
        ]
    },
    "required_documents": [],
}


class EligibilityAgent(BaseAgent):
    """Specialized agent for deterministic scheme eligibility rule evaluation."""

    def __init__(self, mongo: Optional[MongoDBManager] = None) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.ELIGIBILITY,
                description="Eligibility Evaluation Agent",
                system_instruction="Evaluate deterministic eligibility rules and explain results.",
            )
        )
        self._mongo = mongo
        self._evaluator = DeterministicRuleEvaluator()

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        scheme_id = str(task_input.get("scheme_id", "SCHEME-001"))
        citizen_data = task_input.get("citizen_data") or {}
        documents = task_input.get("documents") or []

        logger.info("eligibility_evaluation_started", scheme_id=scheme_id)

        if not citizen_data and not documents:
            return AgentResult(
                task_id=task_input.get("task_id", "task-elig-1"),
                agent=AgentName.ELIGIBILITY,
                status=TaskStatus.COMPLETED,
                output_data={
                    "scheme_id": scheme_id,
                    "scheme_name": f"Scheme {scheme_id}",
                    "verdict": EligibilityVerdict.INSUFFICIENT_INFORMATION,
                    "rules_evaluated": [],
                    "rules_passed": 0,
                    "rules_failed": 0,
                    "rules_unknown": 1,
                    "missing_information": ["annual_income_inr", "category"],
                    "missing_documents": [],
                    "confidence": 0.0,
                },
                explanation=(
                    "Missing required citizen profile data (annual income, category) "
                    "to evaluate eligibility."
                ),
            )

        mongo = self._mongo or get_mongo_manager()
        scheme = mongo.get_scheme_by_id(scheme_id)
        if scheme is None:
            scheme = {
                **_DEFAULT_BASELINE_SCHEME,
                "scheme_id": scheme_id,
                "name": f"Scheme {scheme_id}",
            }

        facts = normalize_citizen_facts(
            inline_citizen_data=citizen_data,
            inline_documents=documents,
        )
        evaluation = self._evaluator.evaluate_scheme(scheme, facts)

        rules_evaluated = [
            EligibilityRule(
                rule_id=t.rule_id,
                rule_name=t.rule_id,
                description=t.reason,
                field=t.field,
                operator=t.operator,
                threshold=t.expected,
                actual_value=t.actual,
                passed=t.passed,
                source=evaluation.source_url,
            ).model_dump()
            for t in evaluation.traces
        ]

        if evaluation.verdict == EligibilityVerdict.LIKELY_ELIGIBLE:
            explanation = (
                f"Citizen meets all {evaluation.rules_passed} deterministic criteria for "
                f"{evaluation.scheme_name} ({evaluation.match_score}% match)."
            )
            if evaluation.missing_documents:
                explanation += f" Missing document(s): {', '.join(evaluation.missing_documents)}."
        elif evaluation.verdict == EligibilityVerdict.NOT_ELIGIBLE:
            fail_summary = "; ".join(f.reason for f in evaluation.failed_rules)
            explanation = f"Not eligible for {evaluation.scheme_name}: {fail_summary}"
        else:
            explanation = (
                f"Insufficient information for {evaluation.scheme_name}. "
                f"Missing facts: {', '.join(evaluation.missing_information)}."
            )

        return AgentResult(
            task_id=task_input.get("task_id", "task-elig-1"),
            agent=AgentName.ELIGIBILITY,
            status=TaskStatus.COMPLETED,
            output_data={
                "scheme_id": evaluation.scheme_id,
                "scheme_name": evaluation.scheme_name,
                "verdict": evaluation.verdict,
                "rules_evaluated": rules_evaluated,
                "rules_passed": evaluation.rules_passed,
                "rules_failed": evaluation.rules_failed,
                "rules_unknown": evaluation.rules_unknown,
                "missing_information": evaluation.missing_information,
                "missing_documents": evaluation.missing_documents,
                "confidence": round(evaluation.match_score / 100.0, 2),
                "source": evaluation.source_url,
            },
            explanation=explanation,
        )
