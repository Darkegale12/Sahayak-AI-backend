"""
Citizen AI Engine — RAG Ingestion Pipeline Interface.

Layer:
    Core → RAG → Ingestion

Responsibility:
    Interface for ingesting government scheme circulars, cleaning text,
    chunking into semantically coherent units, embedding, and storing in Qdrant.
"""

from __future__ import annotations

from typing import Any

from app.integrations.qdrant.client import QdrantClient
from app.observability.logging import get_logger
from app.rag.embeddings.provider import RAGEmbeddingService
from app.rag.metadata.schema import RAGDocumentChunk

logger = get_logger(__name__)


class RAGIngestionPipeline:
    """Document Ingestion pipeline for RAG scheme repository."""

    def __init__(self, qdrant_client: QdrantClient, embedding_service: RAGEmbeddingService) -> None:
        self._qdrant = qdrant_client
        self._embeddings = embedding_service

    async def ingest_chunk(self, chunk: RAGDocumentChunk) -> bool:
        """Ingest a single scheme document chunk into Qdrant."""
        logger.info("ingesting_chunk", chunk_id=chunk.chunk_id, scheme=chunk.scheme_name)

        embeddings = await self._embeddings.embed_documents([chunk.content])
        if not embeddings:
            return False

        point = {
            "id": chunk.chunk_id,
            "vector": embeddings[0],
            "payload": chunk.model_dump(),
        }

        return await self._qdrant.upsert([point])
