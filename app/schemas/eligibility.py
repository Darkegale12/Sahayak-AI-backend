"""
Citizen AI Engine — Eligibility Schemas.

Layer:
    Core → Schemas → Eligibility

Responsibility:
    Data contracts for eligibility evaluation. The LLM is NOT the
    sole eligibility decision-maker. Eligibility is determined by:
      1. Government rules (deterministic)
      2. Structured citizen data
      3. Retrieved authoritative scheme information
      4. Rule engine evaluation
      5. LLM-generated explanation (advisory only)

    The verdict is always one of: LIKELY_ELIGIBLE, NOT_ELIGIBLE,
    INSUFFICIENT_INFORMATION, or REQUIRES_HUMAN_REVIEW.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import EligibilityVerdict


class EligibilityRule(BaseModel):
    """A single eligibility rule evaluated against citizen data."""

    rule_id: str
    rule_name: str
    description: str
    field: str = Field(description="Citizen data field evaluated (e.g., 'annual_income')")
    operator: str = Field(description="Comparison operator (e.g., 'lte', 'eq', 'in')")
    threshold: Any = Field(description="Expected value or range")
    actual_value: Any | None = Field(default=None, description="Citizen's actual value")
    passed: bool | None = Field(default=None)
    source: str | None = Field(default=None, description="Official source of this rule")


class EligibilityResult(BaseModel):
    """Structured eligibility evaluation output."""

    scheme_id: str
    scheme_name: str
    verdict: EligibilityVerdict
    rules_evaluated: list[EligibilityRule] = Field(default_factory=list)
    rules_passed: int = 0
    rules_failed: int = 0
    rules_unknown: int = 0
    missing_information: list[str] = Field(
        default_factory=list,
        description="Data points needed but not available",
    )
    missing_documents: list[str] = Field(
        default_factory=list,
        description="Documents required but not yet provided",
    )
    explanation: str | None = Field(
        default=None,
        description="LLM-generated plain-language explanation (advisory)",
    )
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    source: str | None = Field(default=None, description="Official source for eligibility criteria")


class EligibilityRequest(BaseModel):
    """Request to evaluate eligibility for a scheme."""

    scheme_id: str
    citizen_data: dict[str, Any] = Field(
        description="Structured citizen profile data for rule evaluation"
    )
    documents: list[str] = Field(
        default_factory=list,
        description="Document IDs that have been processed",
    )


class EligibilityResponse(BaseModel):
    """Response from eligibility evaluation."""

    result: EligibilityResult
    processing_time_ms: float | None = None
