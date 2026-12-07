"""Tests for workflow restart and recovery."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from claims_review.models import (
    ClaimPacket,
    ReviewDecision,
    ReviewerPrincipal,
    ReviewStatus,
)
from claims_review.reviewer_queue import ReviewerQueue
from claims_review.storage import WorkflowStore
from claims_review.workflow import (
    ClaimReviewWorkflow,
    WorkflowError,
)


@pytest.fixture
def packet():
    path = Path("examples/claim_packet.json")
    return ClaimPacket.model_validate(
        json.loads(path.read_text(encoding="utf-8"))
    )


@pytest.fixture
def reviewer(packet):
    return ReviewerPrincipal(
        reviewer_id="recovery-reviewer",
        tenant_id=packet.tenant_id,
        role="claim_specialist",
        authenticated=True,
        scopes=["claims:review"],
    )


def test_recovery_restores_pending_review_queue(tmp_path, packet, reviewer):
    store = WorkflowStore(tmp_path / "evidence")

    first = ClaimReviewWorkflow(store=store)
    state = first.start(packet, "recovery-key-001")

    # Simulate a new application instance.
    second = ClaimReviewWorkflow(store=store)
    restored = second.recover(packet.claim_id)

    assert restored["claim_id"] == packet.claim_id

    first_flag_id = restored["flags"][0]["flag_id"]

    updated = second.submit_review(
        packet.claim_id,
        reviewer,
        first_flag_id,
        ReviewDecision.NOT_CONFIRMED,
        "Reviewed after application recovery.",
    )

    assert len(updated["reviews"]) == 1


def test_recovery_preserves_original_deadline(tmp_path, packet):
    store = WorkflowStore(tmp_path / "evidence")

    first = ClaimReviewWorkflow(store=store, timeout_seconds=300)
    state = first.start(packet, "recovery-key-002")

    flag_id = state["flags"][0]["flag_id"]
    original_deadline = state["review_deadlines"][flag_id]

    second = ClaimReviewWorkflow(store=store, timeout_seconds=300)
    second.recover(packet.claim_id)

    recovered_state = second.get_state(packet.claim_id)

    assert recovered_state["review_deadlines"][flag_id] == original_deadline


def test_recovery_does_not_reset_expired_deadline(tmp_path, packet):
    store = WorkflowStore(tmp_path / "evidence")

    workflow = ClaimReviewWorkflow(
        store=store,
        timeout_seconds=300,
    )

    state = workflow.start(packet, "recovery-key-003")
    flag_id = state["flags"][0]["flag_id"]

    # Set a deadline in the past to simulate an expired review.
    old_deadline = datetime.now(timezone.utc) - timedelta(seconds=10)
    state["review_deadlines"][flag_id] = old_deadline.isoformat()
    store.save_snapshot(packet.claim_id, state)

    recovered = ClaimReviewWorkflow(
        store=store,
        timeout_seconds=300,
    )
    recovered.recover(packet.claim_id)

    queue = recovered._queues[packet.claim_id]

    assert queue.get_status(flag_id) == ReviewStatus.TIMED_OUT


def test_recovery_of_unknown_claim_fails(tmp_path):
    workflow = ClaimReviewWorkflow(
        store=WorkflowStore(tmp_path / "evidence")
    )

    with pytest.raises(WorkflowError):
        workflow.recover("UNKNOWN-CLAIM")


def test_recovery_rejects_missing_deadline(tmp_path, packet):
    store = WorkflowStore(tmp_path / "evidence")

    workflow = ClaimReviewWorkflow(store=store)
    state = workflow.start(packet, "recovery-key-004")

    state["review_deadlines"] = {}
    store.save_snapshot(packet.claim_id, state)

    recovered = ClaimReviewWorkflow(store=store)

    with pytest.raises(WorkflowError):
        recovered.recover(packet.claim_id)


def test_recovery_writes_audit_event(tmp_path, packet):
    store = WorkflowStore(tmp_path / "evidence")

    first = ClaimReviewWorkflow(store=store)
    first.start(packet, "recovery-key-005")

    second = ClaimReviewWorkflow(store=store)
    second.recover(packet.claim_id)

    events = store.read_audit_events(packet.claim_id)

    assert any(
        event["event_type"] == "workflow_recovered"
        for event in events
    )