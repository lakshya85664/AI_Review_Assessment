"""Tests for claim workflow orchestration."""

import json
from pathlib import Path

import pytest

from claims_review.models import (
    ClaimPacket,
    ReviewDecision,
    ReviewerPrincipal,
)
from claims_review.storage import WorkflowStore
from claims_review.workflow import (
    ClaimReviewWorkflow,
    IdempotencyConflictError,
    WorkflowError,
)


@pytest.fixture
def packet():
    path = Path("examples/claim_packet.json")
    return ClaimPacket.model_validate(
        json.loads(path.read_text(encoding="utf-8"))
    )


@pytest.fixture
def workflow(tmp_path):
    return ClaimReviewWorkflow(
        store=WorkflowStore(tmp_path / "evidence")
    )


@pytest.fixture
def reviewer(packet):
    return ReviewerPrincipal(
        reviewer_id="reviewer-001",
        tenant_id=packet.tenant_id,
        role="claim_specialist",
        authenticated=True,
        scopes=["claims:review"],
    )


def test_start_runs_screening_and_persists_state(workflow, packet):
    state = workflow.start(packet, "claim-request-001")

    assert state["claim_id"] == packet.claim_id
    assert len(state["flags"]) > 0
    assert state["workflow_status"] == "awaiting_human_review"

    restored = workflow.get_state(packet.claim_id)

    assert restored["idempotency_key"] == "claim-request-001"


def test_same_idempotency_key_does_not_create_second_workflow(
    workflow, packet
):
    first = workflow.start(packet, "claim-request-002")
    second = workflow.start(packet, "claim-request-002")

    assert first["flags"] == second["flags"]

    events = workflow.store.read_audit_events(packet.claim_id)

    assert len(events) == 1


def test_different_idempotency_key_is_rejected(workflow, packet):
    workflow.start(packet, "claim-request-003")

    with pytest.raises(IdempotencyConflictError):
        workflow.start(packet, "claim-request-004")


def test_invalid_idempotency_key_is_rejected(workflow, packet):
    with pytest.raises(ValueError):
        workflow.start(packet, "short")


def test_human_review_updates_persisted_disposition(
    workflow, packet, reviewer
):
    state = workflow.start(packet, "claim-request-005")
    first_flag = state["flags"][0]["flag_id"]

    updated = workflow.submit_review(
        claim_id=packet.claim_id,
        reviewer=reviewer,
        flag_id=first_flag,
        decision=ReviewDecision.NOT_CONFIRMED,
        reason="Evidence does not confirm this flag.",
    )

    assert len(updated["reviews"]) == 1
    assert updated["flags"][0]["status"] == "dismissed"

    persisted = workflow.get_state(packet.claim_id)

    assert len(persisted["reviews"]) == 1


def test_duplicate_human_review_is_rejected(
    workflow, packet, reviewer
):
    state = workflow.start(packet, "claim-request-006")
    first_flag = state["flags"][0]["flag_id"]

    workflow.submit_review(
        packet.claim_id,
        reviewer,
        first_flag,
        ReviewDecision.NOT_CONFIRMED,
        "Evidence does not confirm this flag.",
    )

    with pytest.raises(WorkflowError):
        workflow.submit_review(
            packet.claim_id,
            reviewer,
            first_flag,
            ReviewDecision.CONFIRMED,
            "Second decision should be rejected.",
        )


def test_unknown_claim_cannot_receive_review(workflow, reviewer):
    with pytest.raises(WorkflowError):
        workflow.submit_review(
            "UNKNOWN-CLAIM",
            reviewer,
            "UNKNOWN-FLAG",
            ReviewDecision.CONFIRMED,
            "Invalid workflow test.",
        )   