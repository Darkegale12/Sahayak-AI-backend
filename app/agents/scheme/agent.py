"""
Citizen AI Engine — Scheme Recommendation Agent.

Layer:
    Core → Agents → Scheme

Responsibility:
    Retrieves candidate public welfare schemes from Qdrant vector database (RAG),
    ranks results by citizen eligibility signals, and returns structured scheme recommendations.
    Must ensure traceability to official government sources.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.rag.retrieval.retriever import SchemeRetriever
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)

SCHEME_INSTRUCTION = """
You are the Scheme Recommendation Agent.
Your responsibility is to analyze citizen profile & intent, search authoritative scheme databases via RAG tools,
and recommend relevant government welfare schemes with exact source URLs.
Never invent government schemes.
"""


class SchemeRecommendationAgent(BaseAgent):
    """Specialized agent for finding and ranking government welfare schemes."""

    def __init__(self, retriever: SchemeRetriever) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.SCHEME,
                description="Scheme Recommendation Agent",
                system_instruction=SCHEME_INSTRUCTION,
            )
        )
        self._retriever = retriever

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        query = task_input.get("query", "")
        logger.info("scheme_recommendation_started", query=query)

        # Retrieve candidate schemes via RAG
        retrieved = await self._retriever.retrieve_relevant_schemes(query=query, limit=5)

        return AgentResult(
            task_id=task_input.get("task_id", "task-scheme-1"),
            agent=AgentName.SCHEME,
            status=TaskStatus.COMPLETED,
            output_data={
                "query": query,
                "recommendations": retrieved,
            },
            sources=[doc["source_url"] for doc in retrieved if doc.get("source_url")],
            explanation=f"Found {len(retrieved)} authoritative scheme matches via vector search.",
        )
