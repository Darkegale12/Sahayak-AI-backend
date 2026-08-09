"""
Citizen AI Engine — RAG Embedding Wrapper.

Layer:
    Core → RAG → Embeddings

Responsibility:
    Provides embedding generation for the RAG ingestion and retrieval pipeline.
    Uses configured EmbeddingProvider (Gemini or SentenceTransformers).
"""

from __future__ import annotations

from app.providers.base import EmbeddingProvider, EmbeddingResponse


class RAGEmbeddingService:
    """Service wrapping embedding generation for RAG operations."""

    def __init__(self, provider: EmbeddingProvider) -> None:
        self._provider = provider

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single query string for semantic retrieval."""
        res: EmbeddingResponse = await self._provider.embed([query])
        return res.embeddings[0] if res.embeddings else []

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document chunk texts."""
        res: EmbeddingResponse = await self._provider.embed(texts)
        return res.embeddings
