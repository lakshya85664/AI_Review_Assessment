
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from claims_review.ai_screen import screen_claim
from claims_review.models import (
    ClaimPacket,
    ReviewDecision,
    ReviewStatus,
    ReviewerPrincipal,
)
from claims_review.reviewer_queue import (
    DuplicateReviewError,
    ReviewerQueue,
    ReviewQueueError,
    ReviewTimeoutError,
    ReviewerAuthorizationError,
)


ROOT = Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.current = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.current

    def advance(self, seconds: int):
        self.current += timedelta(seconds=seconds)


@pytest.fixture
def packet():
    data = json.loads(
        (ROOT / "examples" / "claim_packet.json").read_text(
            encoding="utf-8"
        )
    )
    return ClaimPacket.model_validate(data)


@pytest.fixture
def flag(packet):
    return screen_claim(packet)[0]


@pytest.fixture
def reviewer():
    return ReviewerPrincipal(
        reviewer_id="REVIEWER-001",
        tenant_id="TENANT-DEMO-01",
        role="claim_specialist",
        authenticated=True,
        scopes=["claims:review"],
    )


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def queue(clock):
    return ReviewerQueue(timeout_seconds=300, clock=clock)


def test_authorized_reviewer_can_submit_review(
    packet, flag, reviewer, queue
):
    queue.enqueue(flag)

    result = queue.submit_review(
        packet,
        flag,
        reviewer,
        ReviewDecision.CONFIRMED,
        "Evidence verified by specialist.",
    )

    assert result.status == ReviewStatus.COMPLETED
    assert result.reviewer_id == reviewer.reviewer_id
    assert queue.get_status(flag.flag_id) == ReviewStatus.COMPLETED


def test_unauthenticated_reviewer_is_rejected(
    packet, flag, reviewer, queue
):
    queue.enqueue(flag)
    reviewer.authenticated = False

    with pytest.raises(ReviewerAuthorizationError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Evidence verified.",
        )


def test_wrong_role_is_rejected(packet, flag, reviewer, queue):
    queue.enqueue(flag)
    reviewer.role = "claim_requester"

    with pytest.raises(ReviewerAuthorizationError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Evidence verified.",
        )


def test_missing_scope_is_rejected(packet, flag, reviewer, queue):
    queue.enqueue(flag)
    reviewer.scopes = []

    with pytest.raises(ReviewerAuthorizationError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Evidence verified.",
        )


def test_cross_tenant_reviewer_is_rejected(
    packet, flag, reviewer, queue
):
    queue.enqueue(flag)
    reviewer.tenant_id = "OTHER-TENANT"

    with pytest.raises(ReviewerAuthorizationError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Evidence verified.",
        )


def test_requester_cannot_review_own_claim(
    packet, flag, reviewer, queue
):
    packet.metadata["requester_id"] = reviewer.reviewer_id
    queue.enqueue(flag)

    with pytest.raises(ReviewerAuthorizationError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Evidence verified.",
        )


def test_review_reason_is_required(packet, flag, reviewer, queue):
    queue.enqueue(flag)

    with pytest.raises(ReviewQueueError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "No",
        )

    assert queue.get_status(flag.flag_id) == ReviewStatus.PENDING


def test_duplicate_review_is_rejected(
    packet, flag, reviewer, queue
):
    queue.enqueue(flag)

    queue.submit_review(
        packet,
        flag,
        reviewer,
        ReviewDecision.CONFIRMED,
        "Evidence verified.",
    )

    with pytest.raises(DuplicateReviewError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.NOT_CONFIRMED,
            "Second decision attempt.",
        )


def test_timeout_is_detected(packet, flag, reviewer, queue, clock):
    queue.enqueue(flag)
    clock.advance(301)

    assert queue.get_status(flag.flag_id) == ReviewStatus.TIMED_OUT

    with pytest.raises(ReviewTimeoutError):
        queue.submit_review(
            packet,
            flag,
            reviewer,
            ReviewDecision.CONFIRMED,
            "Late review attempt.",
        )


def test_no_response_never_means_approval(flag, queue, clock):
    queue.enqueue(flag)
    clock.advance(301)

    assert queue.get_review(flag.flag_id) is None
    assert queue.get_status(flag.flag_id) == ReviewStatus.TIMED_OUT
