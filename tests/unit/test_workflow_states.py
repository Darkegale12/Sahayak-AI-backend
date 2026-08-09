"""Unit tests for workflow state transitions."""

from app.schemas.common import AgentContext
from app.workflows.engine import WorkflowEngine
from app.workflows.states import WorkflowPhase


def test_workflow_engine_lifecycle():
    engine = WorkflowEngine()
    ctx = AgentContext()
    wf = engine.create_workflow("req-1", ctx)

    assert wf.current_phase == WorkflowPhase.REQUEST_RECEIVED

    next_wf = engine.transition_phase(wf.workflow_id, WorkflowPhase.INTENT_ANALYZED)
    assert next_wf.current_phase == WorkflowPhase.INTENT_ANALYZED
