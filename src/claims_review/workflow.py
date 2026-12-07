"""Orchestration for the synthetic AI-assisted claim review workflow."""

from copy import deepcopy
from typing import Any

from claims_review.ai_screen import screen_claim
from claims_review.disposition import evaluate_disposition
from claims_review.evidence_flags import validate_flags
from claims_review.models import (
    ClaimPacket,
    DispositionStatus,
    FlagStatus,
    HumanReview,
    ReviewDecision,
    ReviewFlag,
    ReviewerPrincipal,
)
from claims_review.reviewer_queue import ReviewerQueue
from claims_review.storage import WorkflowStore
from claims_review.triage import prioritize_flags


class WorkflowError(Exception):
    """Base exception for claim workflow errors."""


class IdempotencyConflictError(WorkflowError):
    """Raised when a claim is submitted with a different idempotency key."""


class ClaimReviewWorkflow:
    """Coordinate screening, human review, disposition, and persistence."""

    def __init__(
        self,
        store: WorkflowStore | None = None,
        timeout_seconds: int = 300,
    ):
        self.store = store or WorkflowStore()
        self.timeout_seconds = timeout_seconds
        self._queues: dict[str, ReviewerQueue] = {}

    def _load_state(self, claim_id: str) -> dict[str, Any] | None:
        return self.store.load_snapshot(claim_id)

    def _save_state(
        self,
        claim_id: str,
        state: dict[str, Any],
        event_type: str,
        details: dict[str, Any],
    ) -> None:
        self.store.save_snapshot(claim_id, state)
        self.store.append_audit_event(
            claim_id=claim_id,
            event_type=event_type,
            details=details,
        )

    @staticmethod
    def _models_from_state(
        state: dict[str, Any],
    ) -> tuple[ClaimPacket, list[ReviewFlag], list[HumanReview]]:
        packet = ClaimPacket.model_validate(state["packet"])

        flags = [
            ReviewFlag.model_validate(item)
            for item in state["flags"]
        ]

        reviews = [
            HumanReview.model_validate(item)
            for item in state["reviews"]
        ]

        return packet, flags, reviews

    def start(
        self,
        packet: ClaimPacket,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Start screening once for a claim and idempotency key."""

        if not idempotency_key or len(idempotency_key.strip()) < 8:
            raise ValueError("Idempotency key must contain at least 8 characters.")

        existing = self._load_state(packet.claim_id)

        if existing is not None:
            if existing.get("idempotency_key") != idempotency_key:
                raise IdempotencyConflictError(
                    "This claim already has a workflow with a different "
                    "idempotency key."
                )

            return deepcopy(existing)

        flags = prioritize_flags(
            validate_flags(screen_claim(packet), packet)
        )

        queue = ReviewerQueue(timeout_seconds=self.timeout_seconds)

        review_deadlines = {}

        for flag in flags:
            deadline = queue.enqueue(flag)
            review_deadlines[flag.flag_id] = deadline.isoformat()

        self._queues[packet.claim_id] = queue

        if flags:
            disposition = DispositionStatus.HOLD_FOR_HUMAN
            explanation = "Screening flags require human review."
            workflow_status = "awaiting_human_review"
        else:
            disposition = DispositionStatus.CONTINUE_WITH_PERMITTED_WORK
            explanation = "No screening flags were generated."
            workflow_status = "screening_completed"

        state = {
            "claim_id": packet.claim_id,
            "tenant_id": packet.tenant_id,
            "idempotency_key": idempotency_key,
            "workflow_status": workflow_status,
            "packet": packet.model_dump(mode="json"),
            "flags": [
                flag.model_dump(mode="json") for flag in flags
            ],
            "reviews": [],
            "disposition": disposition.value,
            "review_deadlines": review_deadlines,
            "explanation": explanation,
            "adverse_action_executed": False,
        }

        self._save_state(
            packet.claim_id,
            state,
            "screening_completed",
            {
                "flag_count": len(flags),
                "workflow_status": workflow_status,
            },
        )

        return deepcopy(state)

    def submit_review(
        self,
        claim_id: str,
        reviewer: ReviewerPrincipal,
        flag_id: str,
        decision: ReviewDecision,
        reason: str,
    ) -> dict[str, Any]:
        """Record one authorized human decision and recalculate disposition."""

        state = self._load_state(claim_id)

        if state is None:
            raise WorkflowError("No workflow exists for this claim.")

        if state.get("adverse_action_executed"):
            raise WorkflowError(
                "The workflow is already marked as executed."
            )

        packet, flags, reviews = self._models_from_state(state)

        flag = next(
            (item for item in flags if item.flag_id == flag_id),
            None,
        )

        if flag is None:
            raise WorkflowError("The requested flag does not exist.")

        if any(review.flag_id == flag_id for review in reviews):
            raise WorkflowError(
                "A human decision already exists for this flag."
            )

        queue = self._queues.get(claim_id)

        if queue is None:
            raise WorkflowError(
                "The review queue is not restored. "
                "Use the recovery operation before submitting reviews."
            )

        review = queue.submit_review(
            packet=packet,
            flag=flag,
            reviewer=reviewer,
            decision=decision,
            reason=reason,
        )

        status_by_decision = {
            ReviewDecision.CONFIRMED: FlagStatus.CONFIRMED,
            ReviewDecision.NOT_CONFIRMED: FlagStatus.DISMISSED,
            ReviewDecision.NEEDS_MORE_INFORMATION:
                FlagStatus.NEEDS_MORE_INFORMATION,
        }

        updated_flags = [
            item.model_copy(
                update={"status": status_by_decision[decision]}
            )
            if item.flag_id == flag_id
            else item
            for item in flags
        ]

        updated_reviews = [*reviews, review]

        result = evaluate_disposition(
            packet,
            updated_flags,
            updated_reviews,
        )

        state["flags"] = [
            item.model_dump(mode="json") for item in updated_flags
        ]
        state["reviews"] = [
            item.model_dump(mode="json") for item in updated_reviews
        ]
        state["disposition"] = result["status"].value
        state["explanation"] = result["reason"]
        state["workflow_status"] = (
            "awaiting_human_review"
            if result["status"] == DispositionStatus.HOLD_FOR_HUMAN
            else "review_completed"
        )

        self._save_state(
            claim_id,
            state,
            "human_review_completed",
            {
                "decision": decision.value,
                "remaining_flags": sum(
                    1
                    for item in updated_flags
                    if item.flag_id not in {
                        review.flag_id for review in updated_reviews
                    }
                ),
                "disposition": result["status"].value,
            },
        )

        return deepcopy(state)

    def get_state(self, claim_id: str) -> dict[str, Any] | None:
        """Return the persisted workflow state."""

        state = self._load_state(claim_id)
        return deepcopy(state) if state is not None else None

    def recover(self, claim_id: str) -> dict[str, Any]:
        """Restore a persisted workflow and its original pending deadlines."""

        state = self._load_state(claim_id)

        if state is None:
            raise WorkflowError("No saved workflow exists for this claim.")

        packet, flags, reviews = self._models_from_state(state)

        if packet.claim_id != claim_id:
            raise WorkflowError("Recovered claim ID does not match.")

        reviewed_flag_ids = {review.flag_id for review in reviews}
        deadlines = state.get("review_deadlines", {})

        queue = ReviewerQueue(timeout_seconds=self.timeout_seconds)

        for flag in flags:
            if flag.flag_id in reviewed_flag_ids:
                continue

            deadline_text = deadlines.get(flag.flag_id)

            if not deadline_text:
                raise WorkflowError(
                    f"Missing persisted deadline for flag {flag.flag_id}."
                )

            from datetime import datetime

            try:
                deadline = datetime.fromisoformat(deadline_text)
            except ValueError as exc:
                raise WorkflowError(
                    f"Invalid persisted deadline for flag {flag.flag_id}."
                ) from exc

            queue.restore_pending(flag, deadline)

        self._queues[claim_id] = queue

        self.store.append_audit_event(
            claim_id,
            "workflow_recovered",
            {
                "restored_flag_count": len(flags),
                "completed_review_count": len(reviews),
            },
        )

        return deepcopy(state)