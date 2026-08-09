"""
Citizen AI Engine — Scheme Schemas.

Layer:
    Core → Schemas → Schemes

Responsibility:
    Data contracts for scheme search, recommendation, and retrieval.
    Every scheme recommendation must carry source metadata to ensure
    traceability to authoritative government sources.

    The AI engine must NOT fabricate scheme names, eligibility criteria,
    deadlines, subsidy amounts, or required documents.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class SchemeMetadata(BaseModel):
    """Authoritative metadata for a government welfare scheme."""

    scheme_id: str
    name: str
    department: str | None = None
    state: str | None = Field(default=None, description="State or 'Central'")
    category: str | None = Field(default=None, description="e.g., Housing, Agriculture, Education")
    effective_date: date | None = None
    source_url: str | None = Field(default=None, description="Official government URL")
    last_updated: date | None = None
    document_version: str | None = None


class SchemeRecommendation(BaseModel):
    """A single scheme recommendation with relevance scoring."""

    scheme_id: str
    name: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    eligibility_indicators: list[str] = Field(
        default_factory=list,
        description="High-level eligibility signals (e.g., 'income below 2.5L')",
    )
    benefits: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    source: str = Field(description="Authoritative source URL or reference")
    explanation: str | None = Field(
        default=None, description="Why this scheme is relevant to the citizen"
    )
    metadata: SchemeMetadata | None = None


class SchemeSearchRequest(BaseModel):
    """Request to search for welfare schemes."""

    query: str = Field(description="Natural language search query")
    state: str | None = None
    category: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    citizen_context: dict[str, Any] = Field(
        default_factory=dict,
        description="Citizen profile data to improve relevance",
    )


class SchemeSearchResponse(BaseModel):
    """Response containing scheme search/recommendation results."""

    query: str
    schemes: list[SchemeRecommendation] = Field(default_factory=list)
    total_found: int = 0
    sources_consulted: list[str] = Field(default_factory=list)
