"""Unit tests for agent instantiation and tool execution."""

import pytest
from app.agents.eligibility.agent import EligibilityAgent
from app.schemas.common import AgentContext, EligibilityVerdict, TaskStatus


@pytest.mark.asyncio
async def test_eligibility_agent_execution():
    agent = EligibilityAgent()
    ctx = AgentContext()

    res = await agent.execute(
        {"scheme_id": "SCHEME-01", "citizen_data": {"annual_income": 150000}},
        ctx,
    )

    assert res.status == TaskStatus.COMPLETED
    assert res.output_data["verdict"] == EligibilityVerdict.LIKELY_ELIGIBLE
