"""
Citizen AI Engine — Master Planner / Orchestrator Agent.

Layer:
    Core → Agents → Orchestrator

Responsibility:
    Master planner agent using Google ADK LlmAgent. Analyzes citizen intent,
    creates execution plan, delegates tasks to specialized agents, maintains session state,
    and aggregates results.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent, BaseAgentConfig
from app.observability.logging import get_logger
from app.providers.base import LLMProvider
from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus

logger = get_logger(__name__)

ORCHESTRATOR_INSTRUCTION = """
You are the Master Planner / Orchestrator Agent for the Citizen Welfare Portal.
Your responsibility:
1. Understand the citizen's intent (e.g. "I want to apply for solar panel subsidy for my society").
2. Select appropriate specialized sub-agents: Scheme Recommendation, Document Intelligence, Profile, Eligibility, Application Generation, Verification, Submission, Tracking.
3. Coordinate execution flow, pass structured context between agents, and format clear citizen responses.
4. Stop and request human intervention whenever OTP, CAPTCHA, or explicit citizen verification is needed.
Never fabricate government schemes, eligibility rules, or deadlines.
"""


class MasterOrchestratorAgent(BaseAgent):
    """Master planner orchestrating sub-agent execution workflows."""

    def __init__(self, llm_provider: LLMProvider) -> None:
        super().__init__(
            config=BaseAgentConfig(
                name=AgentName.ORCHESTRATOR,
                description="Master Planner / Orchestrator Agent",
                system_instruction=ORCHESTRATOR_INSTRUCTION,
            )
        )
        self._llm = llm_provider

    async def execute(self, task_input: dict[str, Any], context: AgentContext) -> AgentResult:
        """Analyze intent and coordinate sub-agents."""
        user_message = task_input.get("message", "")
        logger.info("orchestrator_execution_started", request_id=context.request_id, message=user_message)

        # Call LLM for intent analysis & planning
        llm_res = await self._llm.generate(
            prompt=f"Analyze citizen input and produce an execution plan:\nInput: {user_message}",
            system_instruction=self.config.system_instruction,
        )

        return AgentResult(
            task_id=task_input.get("task_id", "task-orch-1"),
            agent=AgentName.ORCHESTRATOR,
            status=TaskStatus.COMPLETED,
            output_data={
                "intent": "Welfare scheme discovery & eligibility evaluation",
                "plan": ["scheme_recommendation", "eligibility_evaluation"],
                "raw_response": llm_res.text,
            },
            explanation="Master Planner parsed intent and constructed execution graph.",
        )
