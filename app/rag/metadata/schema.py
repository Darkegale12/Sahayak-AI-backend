"""
Citizen AI Engine — RAG Metadata Schema.

Layer:
    Core → RAG → Metadata

Responsibility:
    Defines Pydantic models for authoritative scheme document chunks stored
    in Qdrant vector database. Ensures source traceability.
"""

from __future__ import annotations

from datetime import date
from pydantic import BaseModel, Field


class RAGDocumentChunk(BaseModel):
    """Metadata schema for a chunk of authoritative government scheme text."""

    chunk_id: str
    scheme_id: str
    scheme_name: str
    department: str | None = None
    state: str | None = Field(default=None, description="State name or 'Central'")
    category: str | None = None
    effective_date: str | None = None
    source_url: str = Field(description="Authoritative government URL reference")
    last_updated: str | None = None
    document_version: str | None = None
    chunk_index: int = 0
    total_chunks: int = 1
    content: str
