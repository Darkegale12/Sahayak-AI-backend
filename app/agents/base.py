"""
Citizen AI Engine — Base Agent Abstraction & Registry.

Layer:
    Core → Agents → Base

Responsibility:
    Abstract agent configuration and registration system for Google ADK agents.
    Provides uniform initialization, tool registration, and execution interface across all
    specialized AI agents.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable

from pydantic import BaseModel, Field

from app.observability.logging import get_logger
from app.schemas.common import AgentContext, AgentName, AgentResult

logger = get_logger(__name__)


class BaseAgentConfig(BaseModel):
    """Configuration contract for specialized AI agents."""

    name: AgentName
    description: str
    model_name: str = "gemini-3.5-flash"
    temperature: float = 0.1
    max_output_tokens: int = 8192
    system_instruction: str


class BaseAgent(ABC):
    """Abstract base class for all multi-agent components."""

    def __init__(self, config: BaseAgentConfig) -> None:
        self.config = config
        self._tools: list[Callable[..., Any]] = []

    def register_tool(self, tool_func: Callable[..., Any]) -> None:
        """Register a Python function tool for ADK function calling."""
        self._tools.append(tool_func)
        logger.info("tool_registered", agent=self.config.name, tool=tool_func.__name__)

    @abstractmethod
    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        """Execute agent reasoning & tool execution pipeline."""
        ...


class AgentRegistry:
    """Central registry of instantiated specialized agents."""

    def __init__(self) -> None:
        self._agents: dict[AgentName, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        self._agents[agent.config.name] = agent
        logger.info("agent_registered", agent=agent.config.name)

    def get(self, name: AgentName) -> BaseAgent | None:
        return self._agents.get(name)
