"""Unit tests for Pydantic contracts and schemas."""

from app.schemas.common import AgentContext, AgentName, AgentResult, TaskStatus
from app.schemas.schemes import SchemeRecommendation


def test_agent_context_instantiation():
    ctx = AgentContext(user_id="user-123")
    assert ctx.user_id == "user-123"
    assert ctx.request_id is not None


def test_agent_result_schema():
    res = AgentResult(
        task_id="t1",
        agent=AgentName.SCHEME,
        status=TaskStatus.COMPLETED,
        explanation="Search completed",
    )
    assert res.agent == AgentName.SCHEME
    assert res.status == TaskStatus.COMPLETED


def test_scheme_recommendation_schema():
    rec = SchemeRecommendation(
        scheme_id="S1",
        name="PM Surya Ghar",
        relevance_score=0.95,
        source="https://pmsuryaghar.gov.in",
    )
    assert rec.relevance_score == 0.95
