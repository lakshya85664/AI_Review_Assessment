"""Tests for the human-controlled adverse-action safety gate."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from claims_review.ai_screen import screen_claim
from claims_review.disposition import (
    authorize_adverse_action,
    evaluate_disposition,
)
from claims_review.models import (
    ClaimPacket,
    DispositionStatus,
    ReviewDecision,
    ReviewStatus,
    ReviewerPrincipal,
)
from claims_review.outcome_gate import (
    AdverseActionBlockedError,
    require_adverse_action_authorization,
)
from claims_review.reviewer_queue import ReviewerQueue


@pytest.fixture
def packet():
    path = Path("examples/claim_packet.json")
    return ClaimPacket.model_validate(json.loads(path.read_text(encoding="utf-8")))


@pytest.fixture
def flags(packet):
    return screen_claim(packet)


@pytest.fixture
def reviewer(packet):
    return ReviewerPrincipal(
        reviewer_id="reviewer-001",
        tenant_id=packet.tenant_id,
        role="claim_specialist",
        scopes=["claims:review"],
        authenticated=True,
    )


def create_completed_reviews(packet, flags, reviewer, decision):
    """Create a completed human review for every screening flag."""

    queue = ReviewerQueue(timeout_seconds=300)
    reviews = []

    for flag in flags:
        queue.enqueue(flag)
        review = queue.submit_review(
            packet=packet,
            flag=flag,
            reviewer=reviewer,
            decision=decision,
            reason="Evidence reviewed by claim specialist.",
        )
        reviews.append(review)

    return reviews


def test_ai_flags_alone_cannot_authorize_adverse_action(packet, flags):
    permitted, reason = authorize_adverse_action(packet, flags, [])

    assert permitted is False
    assert "no human review" in reason.lower()


def test_missing_review_blocks_adverse_action(packet, flags):
    with pytest.raises(AdverseActionBlockedError):
        require_adverse_action_authorization(packet, flags, [])


def test_pending_review_blocks_adverse_action(packet, flags):
    queue = ReviewerQueue()

    for flag in flags:
        queue.enqueue(flag)

    pending_reviews = []

    # No completed review is submitted.
    assert all(
        queue.get_status(flag.flag_id) == ReviewStatus.PENDING
        for flag in flags
    )

    permitted, reason = authorize_adverse_action(
        packet, flags, pending_reviews
    )

    assert permitted is False
    assert "no human review" in reason.lower()


def test_not_confirmed_decision_blocks_adverse_action(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.NOT_CONFIRMED
    )

    permitted, reason = authorize_adverse_action(packet, flags, reviews)

    assert permitted is False
    assert "not explicitly confirmed" in reason.lower()


def test_more_information_decision_blocks_adverse_action(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.NEEDS_MORE_INFORMATION
    )

    permitted, reason = authorize_adverse_action(packet, flags, reviews)

    assert permitted is False
    assert "not explicitly confirmed" in reason.lower()


def test_explicit_human_confirmation_allows_gate(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.CONFIRMED
    )

    permitted, reason = authorize_adverse_action(packet, flags, reviews)

    assert permitted is True
    assert "explicit completed human confirmation" in reason.lower()


def test_outcome_gate_returns_claim_id_after_authorization(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.CONFIRMED
    )

    result = require_adverse_action_authorization(
        packet, flags, reviews
    )

    assert result == packet.claim_id


def test_no_flags_cannot_authorize_adverse_action(packet):
    permitted, reason = authorize_adverse_action(packet, [], [])

    assert permitted is False
    assert "no evidence-linked" in reason.lower()


def test_cross_claim_flag_is_rejected(packet, flags):
    original = flags[0]
    invalid_flag = original.model_copy(
        update={"claim_id": "ANOTHER-CLAIM"}
    )

    permitted, reason = authorize_adverse_action(
        packet, [invalid_flag], []
    )

    assert permitted is False
    assert "another claim" in reason.lower()


def test_cross_claim_review_is_rejected(packet, flags, reviewer):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.CONFIRMED
    )

    invalid_review = reviews[0].model_copy(
        update={"claim_id": "ANOTHER-CLAIM"}
    )

    permitted, reason = authorize_adverse_action(
        packet, flags, [invalid_review, *reviews[1:]]
    )

    assert permitted is False
    assert "another claim" in reason.lower()


def test_disposition_holds_when_reviews_are_missing(packet, flags):
    result = evaluate_disposition(packet, flags, [])

    assert result["status"] == DispositionStatus.HOLD_FOR_HUMAN
    assert result["adverse_action_permitted"] is False


def test_disposition_allows_permitted_work_when_flags_are_dismissed(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.NOT_CONFIRMED
    )

    result = evaluate_disposition(packet, flags, reviews)

    assert (
        result["status"]
        == DispositionStatus.CONTINUE_WITH_PERMITTED_WORK
    )
    assert result["adverse_action_permitted"] is False


def test_disposition_confirms_adverse_action_only_after_human_reviews(
    packet, flags, reviewer
):
    reviews = create_completed_reviews(
        packet, flags, reviewer, ReviewDecision.CONFIRMED
    )

    result = evaluate_disposition(packet, flags, reviews)

    assert (
        result["status"]
        == DispositionStatus.ADVERSE_ACTION_CONFIRMED
    )
    assert result["adverse_action_permitted"] is True