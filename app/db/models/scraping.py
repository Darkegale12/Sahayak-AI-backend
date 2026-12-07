"""Data retrieval, snapshot, and fallback event MongoDB models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.db.models.base import MongoBaseModel, PyObjectId, utc_now


class ScrapingRun(MongoBaseModel):
    """Tracks each execution of a government portal collector (`scraping_runs`)."""

    source_id: PyObjectId
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    status: str = Field(default="running", max_length=32)
    pages_fetched: int = Field(default=0, ge=0)
    changes_detected: bool = False
    errors: list[str] = Field(default_factory=list)


class SourceSnapshot(MongoBaseModel):
    """Stores content hash and parsed metadata for change detection (`source_snapshots`)."""

    run_id: PyObjectId
    source_id: PyObjectId
    url: str = Field(min_length=8, max_length=512)
    content_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    http_status: int = Field(ge=100, le=599)
    parsed_summary: dict[str, Any] = Field(default_factory=dict)
    retrieved_at: datetime = Field(default_factory=utc_now)


class FallbackEvent(MongoBaseModel):
    """Logs when live scraping is blocked/unavailable and fallback is used (`fallback_events`)."""

    source_id: PyObjectId
    url: str = Field(min_length=8, max_length=512)
    reason: str = Field(min_length=2, max_length=200)
    fallback_used: str = Field(min_length=2, max_length=160)
    occurred_at: datetime = Field(default_factory=utc_now)
