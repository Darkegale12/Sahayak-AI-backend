"""
Citizen AI Engine — PostgreSQL Integration.

Layer:
    Core → Integrations → PostgreSQL

Responsibility:
    Async PostgreSQL connection pool management via asyncpg.
    Used for eligibility rules, scheme metadata, and workflow
    state persistence.

Communicates with:
    - app.agents.eligibility (rule queries)
    - app.workflows.engine (state persistence)
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class PostgresClient:
    """Async PostgreSQL client with connection pool lifecycle."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: Any = None

    async def connect(self) -> None:
        """Create the asyncpg connection pool."""
        try:
            import asyncpg

            self._pool = await asyncpg.create_pool(
                dsn=self._dsn,
                min_size=2,
                max_size=10,
                command_timeout=30,
            )
            logger.info("postgres_connected")
        except ImportError:
            logger.warning("asyncpg_not_installed", msg="pip install asyncpg")
        except Exception as e:
            logger.error("postgres_connection_error", error=str(e))

    async def disconnect(self) -> None:
        """Close the connection pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("postgres_disconnected")

    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        """Execute a query and return all rows as dicts."""
        if not self._pool:
            logger.warning("postgres_not_connected")
            return []

        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, *args)
            return [dict(row) for row in rows]

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any] | None:
        """Execute a query and return the first row as a dict."""
        if not self._pool:
            return None

        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, *args)
            return dict(row) if row else None

    async def execute(self, query: str, *args: Any) -> str:
        """Execute a query (INSERT, UPDATE, DELETE)."""
        if not self._pool:
            return "NOT_CONNECTED"

        async with self._pool.acquire() as conn:
            return await conn.execute(query, *args)

    @property
    def is_connected(self) -> bool:
        return self._pool is not None
