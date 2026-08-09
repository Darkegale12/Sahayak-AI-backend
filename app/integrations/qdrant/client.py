"""
Citizen AI Engine — Qdrant Integration.

Layer:
    Core → Integrations → Qdrant

Responsibility:
    Async wrapper around qdrant-client for vector similarity search.
    Used by the RAG retrieval pipeline and scheme recommendation agent
    to find semantically relevant government scheme documents.

Communicates with:
    - app.rag.retrieval (primary consumer)
    - app.agents.scheme (via retrieval service)
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class QdrantClient:
    """Async Qdrant client wrapper with connection lifecycle management."""

    def __init__(self, url: str, api_key: str | None = None, collection_name: str = "scheme_knowledge") -> None:
        self._url = url
        self._api_key = api_key
        self._collection_name = collection_name
        self._client: Any = None

    async def connect(self) -> None:
        """Initialize the Qdrant client connection."""
        try:
            from qdrant_client import QdrantClient as _QdrantClient

            self._client = _QdrantClient(
                url=self._url,
                api_key=self._api_key,
                timeout=30,
            )
            logger.info("qdrant_connected", url=self._url, collection=self._collection_name)
        except ImportError:
            logger.warning("qdrant_client_not_installed", msg="pip install qdrant-client")
        except Exception as e:
            logger.error("qdrant_connection_error", error=str(e))

    async def disconnect(self) -> None:
        """Close the Qdrant client connection."""
        if self._client:
            self._client.close()
            self._client = None
            logger.info("qdrant_disconnected")

    async def search(
        self,
        vector: list[float],
        *,
        collection: str | None = None,
        limit: int = 10,
        score_threshold: float | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Perform vector similarity search.

        Args:
            vector: Query embedding vector.
            collection: Collection name override.
            limit: Max results to return.
            score_threshold: Minimum similarity score.
            filters: Qdrant filter conditions.

        Returns:
            List of matched documents with scores and payloads.
        """
        if not self._client:
            logger.warning("qdrant_not_connected", msg="Returning empty results")
            return []

        try:
            from qdrant_client.models import Filter

            effective_collection = collection or self._collection_name
            results = self._client.query_points(
                collection_name=effective_collection,
                query=vector,
                limit=limit,
                score_threshold=score_threshold,
            )

            return [
                {
                    "id": str(point.id),
                    "score": point.score,
                    "payload": point.payload or {},
                }
                for point in results.points
            ]
        except Exception as e:
            logger.error("qdrant_search_error", error=str(e))
            return []

    async def upsert(
        self,
        points: list[dict[str, Any]],
        *,
        collection: str | None = None,
    ) -> bool:
        """Upsert vectors with payloads.

        Args:
            points: List of dicts with 'id', 'vector', 'payload'.
            collection: Collection name override.

        Returns:
            True if successful.
        """
        if not self._client:
            logger.warning("qdrant_not_connected", msg="Cannot upsert")
            return False

        try:
            from qdrant_client.models import PointStruct

            effective_collection = collection or self._collection_name
            point_structs = [
                PointStruct(
                    id=p["id"],
                    vector=p["vector"],
                    payload=p.get("payload", {}),
                )
                for p in points
            ]

            self._client.upsert(
                collection_name=effective_collection,
                points=point_structs,
            )
            logger.info("qdrant_upserted", count=len(points), collection=effective_collection)
            return True
        except Exception as e:
            logger.error("qdrant_upsert_error", error=str(e))
            return False

    async def ensure_collection(
        self,
        collection: str | None = None,
        vector_size: int = 768,
    ) -> None:
        """Create collection if it doesn't exist."""
        if not self._client:
            return

        try:
            from qdrant_client.models import Distance, VectorParams

            effective_collection = collection or self._collection_name
            collections = self._client.get_collections().collections
            existing = [c.name for c in collections]

            if effective_collection not in existing:
                self._client.create_collection(
                    collection_name=effective_collection,
                    vectors_config=VectorParams(
                        size=vector_size,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info("qdrant_collection_created", collection=effective_collection, vector_size=vector_size)
        except Exception as e:
            logger.error("qdrant_ensure_collection_error", error=str(e))
