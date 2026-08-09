"""
Citizen AI Engine — Redis Integration.

Layer:
    Core → Integrations → Redis

Responsibility:
    Async Redis client wrapper for caching LLM responses, session state,
    and rate limiting.

Communicates with:
    - app.services (cache read/write)
    - app.workflows.engine (session caching)
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class RedisClient:
    """Async Redis client wrapper."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._redis: Any = None

    async def connect(self) -> None:
        """Initialize Redis connection."""
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(self._url, decode_responses=True)
            await self._redis.ping()
            logger.info("redis_connected", url=self._url)
        except ImportError:
            logger.warning("redis_not_installed", msg="pip install redis")
        except Exception as e:
            logger.error("redis_connection_error", error=str(e))

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None
            logger.info("redis_disconnected")

    async def get(self, key: str) -> str | None:
        """Get value by key."""
        if not self._redis:
            return None
        try:
            return await self._redis.get(key)
        except Exception as e:
            logger.error("redis_get_error", key=key, error=str(e))
            return None

    async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> bool:
        """Set value by key with optional TTL."""
        if not self._redis:
            return False
        try:
            await self._redis.set(key, value, ex=ttl_seconds)
            return True
        except Exception as e:
            logger.error("redis_set_error", key=key, error=str(e))
            return False

    async def delete(self, key: str) -> bool:
        """Delete key."""
        if not self._redis:
            return False
        try:
            await self._redis.delete(key)
            return True
        except Exception as e:
            logger.error("redis_delete_error", key=key, error=str(e))
            return False

    @property
    def is_connected(self) -> bool:
        return self._redis is not None
