
"""Human reviewer queue and authorization boundary."""

from datetime import datetime, timedelta, timezone
from typing import Callable
from uuid import uuid4

from claims_review.models import (
    ClaimPacket,
    HumanReview,
    ReviewDecision,
    ReviewFlag,
    ReviewStatus,
    ReviewerPrincipal,
)


class ReviewQueueError(Exception):
    """Raised when a human review request is invalid."""


class ReviewerAuthorizationError(ReviewQueueError):
    """Raised when a reviewer lacks required authorization."""


class ReviewTimeoutError(ReviewQueueError):
    """Raised when the review deadline has expired."""


class DuplicateReviewError(ReviewQueueError):
    """Raised when a flag has already received a review."""


class ReviewerQueue:
    """Manage human review requests for claim screening flags."""

    def __init__(
        self,
        timeout_seconds: int = 300,
        clock: Callable[[], datetime] | None = None,
    ):
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        self.timeout_seconds = timeout_seconds
        self.clock = clock or (lambda: datetime.now(timezone.utc))

        self._pending: dict[str, datetime] = {}
        self._reviews: dict[str, HumanReview] = {}

    def enqueue(self, flag: ReviewFlag) -> datetime:
        """Add a flag to the review queue and return its deadline."""

        if flag.flag_id in self._pending or flag.flag_id in self._reviews:
            raise DuplicateReviewError(
                f"Flag {flag.flag_id} is already in the review queue."
            )

        now = self.clock()

        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Clock must return a timezone-aware datetime")

        self._pending[flag.flag_id] = now
        return now + timedelta(seconds=self.timeout_seconds)

    def restore_pending(
        self,
        flag: ReviewFlag,
        deadline: datetime,
    ) -> None:
        """Restore a pending flag using its original persisted deadline."""

        if flag.flag_id in self._pending or flag.flag_id in self._reviews:
            raise DuplicateReviewError(
                f"Flag {flag.flag_id} is already in the review queue."
            )

        if deadline.tzinfo is None or deadline.utcoffset() is None:
            raise ValueError("Restored deadline must be timezone-aware")

        self._pending[flag.flag_id] = (
            deadline - timedelta(seconds=self.timeout_seconds)
        )

    def authorize(
        self,
        packet: ClaimPacket,
        reviewer: ReviewerPrincipal,
    ) -> None:
        """Validate reviewer identity, role, scope, and tenant."""

        if not reviewer.authenticated:
            raise ReviewerAuthorizationError(
                "Reviewer is not authenticated."
            )

        if reviewer.role != "claim_specialist":
            raise ReviewerAuthorizationError(
                "Reviewer does not have the required role."
            )

        if "claims:review" not in reviewer.scopes:
            raise ReviewerAuthorizationError(
                "Reviewer is missing claims:review scope."
            )

        if reviewer.tenant_id != packet.tenant_id:
            raise ReviewerAuthorizationError(
                "Cross-tenant review is not permitted."
            )

        requester_id = packet.metadata.get("requester_id")

        if requester_id and reviewer.reviewer_id == requester_id:
            raise ReviewerAuthorizationError(
                "A requester cannot review their own claim."
            )

    def submit_review(
        self,
        packet: ClaimPacket,
        flag: ReviewFlag,
        reviewer: ReviewerPrincipal,
        decision: ReviewDecision,
        reason: str,
    ) -> HumanReview:
        """Validate and record an explicit human decision."""

        self.authorize(packet, reviewer)

        if flag.claim_id != packet.claim_id:
            raise ReviewQueueError(
                "Flag does not belong to the supplied claim."
            )

        if flag.flag_id not in self._pending:
            raise ReviewQueueError(
                "Flag has not been added to the review queue."
            )

        if flag.flag_id in self._reviews:
            raise DuplicateReviewError(
                "A decision has already been recorded for this flag."
            )

        if not reason or len(reason.strip()) < 5:
            raise ReviewQueueError(
                "A review reason of at least five characters is required."
            )

        now = self.clock()

        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Clock must return a timezone-aware datetime")

        deadline = self._pending[flag.flag_id] + timedelta(
            seconds=self.timeout_seconds
        )

        if now > deadline:
            raise ReviewTimeoutError(
                "Review deadline expired. The claim remains on hold."
            )

        review = HumanReview(
            review_id=str(uuid4()),
            flag_id=flag.flag_id,
            claim_id=packet.claim_id,
            reviewer_id=reviewer.reviewer_id,
            decision=decision,
            reason=reason.strip(),
            reviewed_at=now,
            status=ReviewStatus.COMPLETED,
        )

        self._reviews[flag.flag_id] = review
        return review

    def get_review(self, flag_id: str) -> HumanReview | None:
        return self._reviews.get(flag_id)

    def get_status(self, flag_id: str) -> ReviewStatus:
        """Return the current review status without assuming approval."""

        if flag_id in self._reviews:
            return ReviewStatus.COMPLETED

        if flag_id not in self._pending:
            raise ReviewQueueError("Unknown review flag.")

        deadline = self._pending[flag_id] + timedelta(
            seconds=self.timeout_seconds
        )

        if self.clock() > deadline:
            return ReviewStatus.TIMED_OUT

        return ReviewStatus.PENDING
