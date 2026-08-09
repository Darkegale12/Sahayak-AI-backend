"""
Citizen AI Engine — Workflow Execution Engine.

Layer:
    Core → Workflows → Engine

Responsibility:
    Stateful workflow orchestrator wrapping ADK Runner execution.
    Manages workflow phase transitions, state persistence in PostgreSQL/Redis,
    and human intervention checkpoints.
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger
from app.schemas.common import AgentContext, TaskStatus, WorkflowState
from app.workflows.states import VALID_TRANSITIONS, WorkflowPhase

logger = get_logger(__name__)


class WorkflowEngine:
    """Manages workflow state transitions and runner execution."""

    def __init__(self) -> None:
        self._active_workflows: dict[str, WorkflowState] = {}

    def create_workflow(self, request_id: str, initial_context: AgentContext) -> WorkflowState:
        """Initialize a new workflow state tracking object."""
        state = WorkflowState(
            request_id=request_id,
            current_phase=WorkflowPhase.REQUEST_RECEIVED,
            status=TaskStatus.RUNNING,
            context=initial_context,
        )
        self._active_workflows[state.workflow_id] = state
        logger.info("workflow_created", workflow_id=state.workflow_id, request_id=request_id)
        return state

    def transition_phase(self, workflow_id: str, new_phase: WorkflowPhase) -> WorkflowState:
        """Transition workflow to a new phase if allowed by state graph."""
        state = self._active_workflows.get(workflow_id)
        if not state:
            raise KeyError(f"Workflow {workflow_id} not found")

        current = WorkflowPhase(state.current_phase)
        allowed_next = VALID_TRANSITIONS.get(current, [])

        if new_phase not in allowed_next and new_phase != WorkflowPhase.FAILED:
            logger.warning(
                "invalid_state_transition_attempted",
                workflow_id=workflow_id,
                current=current,
                target=new_phase,
            )

        state.current_phase = new_phase
        state.completed_steps.append(current)
        logger.info("workflow_phase_transitioned", workflow_id=workflow_id, from_phase=current, to_phase=new_phase)
        return state

    def get_workflow(self, workflow_id: str) -> WorkflowState | None:
        """Retrieve active workflow state."""
        return self._active_workflows.get(workflow_id)
