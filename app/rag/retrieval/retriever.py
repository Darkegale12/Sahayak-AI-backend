"""
Citizen AI Engine — RAG Scheme Retriever.

Layer:
    Core → RAG → Retrieval

Responsibility:
    Executes semantic search against Qdrant vector collection and returns
    ranked, authoritative scheme documents with source provenance.
"""

from __future__ import annotations

from typing import Any

from app.integrations.qdrant.client import QdrantClient
from app.observability.logging import get_logger
from app.rag.embeddings.provider import RAGEmbeddingService

logger = get_logger(__name__)


class SchemeRetriever:
    """Retrieves authoritative welfare scheme information from Qdrant."""

    def __init__(self, qdrant_client: QdrantClient, embedding_service: RAGEmbeddingService) -> None:
        self._qdrant = qdrant_client
        self._embeddings = embedding_service

    async def retrieve_relevant_schemes(
        self, query: str, limit: int = 5, min_score: float = 0.5
    ) -> list[dict[str, Any]]:
        """Search Qdrant for scheme chunks relevant to the user query."""
        logger.info("rag_retrieval_started", query=query, limit=limit)

        query_vector = await self._embeddings.embed_query(query)
        if not query_vector:
            logger.warning("rag_embedding_empty")
            return []

        search_results = await self._qdrant.search(
            vector=query_vector,
            limit=limit,
            score_threshold=min_score,
        )

        retrieved_docs = []
        for match in search_results:
            payload = match.get("payload", {})
            retrieved_docs.append({
                "score": match.get("score"),
                "chunk_id": match.get("id"),
                "scheme_id": payload.get("scheme_id"),
                "scheme_name": payload.get("scheme_name"),
                "content": payload.get("content"),
                "source_url": payload.get("source_url"),
                "metadata": payload,
            })

        logger.info("rag_retrieval_completed", count=len(retrieved_docs))
        return retrieved_docs
