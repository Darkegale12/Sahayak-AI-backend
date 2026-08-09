"""
Citizen AI Engine — Workflow State Definitions & Transitions.

Layer:
    Core → Workflows → States

Responsibility:
    Defines the complete end-to-end lifecycle states for welfare scheme discovery,
    document verification, eligibility reasoning, application generation, human checkpointing,
    submission assistance, and application tracking.
"""

from __future__ import annotations

from enum import StrEnum


class WorkflowPhase(StrEnum):
    """Execution states for multi-agent welfare workflows."""

    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    INTENT_ANALYZED = "INTENT_ANALYZED"
    SCHEMES_RETRIEVED = "SCHEMES_RETRIEVED"
    SCHEME_SELECTED = "SCHEME_SELECTED"
    DOCUMENTS_REQUESTED = "DOCUMENTS_REQUESTED"
    DOCUMENTS_PROCESSED = "DOCUMENTS_PROCESSED"
    ELIGIBILITY_EVALUATED = "ELIGIBILITY_EVALUATED"
    APPLICATION_GENERATED = "APPLICATION_GENERATED"
    USER_REVIEW_REQUIRED = "USER_REVIEW_REQUIRED"
    VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED"
    READY_FOR_SUBMISSION = "READY_FOR_SUBMISSION"
    SUBMITTED = "SUBMITTED"
    TRACKING = "TRACKING"
    COMPLETED = "COMPLETED"

    # Terminal failure / intervention states
    FAILED = "FAILED"
    REQUIRES_USER_ACTION = "REQUIRES_USER_ACTION"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"
    RETRY_PENDING = "RETRY_PENDING"


VALID_TRANSITIONS: dict[WorkflowPhase, list[WorkflowPhase]] = {
    WorkflowPhase.REQUEST_RECEIVED: [WorkflowPhase.INTENT_ANALYZED, WorkflowPhase.FAILED],
    WorkflowPhase.INTENT_ANALYZED: [WorkflowPhase.SCHEMES_RETRIEVED, WorkflowPhase.FAILED],
    WorkflowPhase.SCHEMES_RETRIEVED: [WorkflowPhase.SCHEME_SELECTED, WorkflowPhase.FAILED],
    WorkflowPhase.SCHEME_SELECTED: [WorkflowPhase.DOCUMENTS_REQUESTED, WorkflowPhase.ELIGIBILITY_EVALUATED, WorkflowPhase.FAILED],
    WorkflowPhase.DOCUMENTS_REQUESTED: [WorkflowPhase.DOCUMENTS_PROCESSED, WorkflowPhase.REQUIRES_USER_ACTION, WorkflowPhase.FAILED],
    WorkflowPhase.DOCUMENTS_PROCESSED: [WorkflowPhase.ELIGIBILITY_EVALUATED, WorkflowPhase.FAILED],
    WorkflowPhase.ELIGIBILITY_EVALUATED: [WorkflowPhase.APPLICATION_GENERATED, WorkflowPhase.REQUIRES_USER_ACTION, WorkflowPhase.FAILED],
    WorkflowPhase.APPLICATION_GENERATED: [WorkflowPhase.USER_REVIEW_REQUIRED, WorkflowPhase.FAILED],
    WorkflowPhase.USER_REVIEW_REQUIRED: [WorkflowPhase.VERIFICATION_REQUIRED, WorkflowPhase.READY_FOR_SUBMISSION, WorkflowPhase.FAILED],
    WorkflowPhase.VERIFICATION_REQUIRED: [WorkflowPhase.READY_FOR_SUBMISSION, WorkflowPhase.REQUIRES_USER_ACTION, WorkflowPhase.FAILED],
    WorkflowPhase.READY_FOR_SUBMISSION: [WorkflowPhase.SUBMITTED, WorkflowPhase.FAILED],
    WorkflowPhase.SUBMITTED: [WorkflowPhase.TRACKING, WorkflowPhase.COMPLETED, WorkflowPhase.FAILED],
    WorkflowPhase.TRACKING: [WorkflowPhase.COMPLETED, WorkflowPhase.FAILED],
}
