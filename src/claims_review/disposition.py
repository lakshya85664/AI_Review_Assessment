"""Fail-closed claim disposition rules."""

from claims_review.models import (
    ClaimPacket,
    DispositionStatus,
    HumanReview,
    ReviewDecision,
    ReviewFlag,
    ReviewStatus,
)


def evaluate_disposition(
    packet: ClaimPacket,
    flags: list[ReviewFlag],
    reviews: list[HumanReview],
) -> dict:
    """Determine the next claim state without executing an external action."""

    for flag in flags:
        if flag.claim_id != packet.claim_id:
            raise ValueError("A screening flag belongs to another claim.")

    review_by_flag = {review.flag_id: review for review in reviews}

    for review in reviews:
        if review.claim_id != packet.claim_id:
            raise ValueError("A human review belongs to another claim.")

    if not flags:
        return {
            "claim_id": packet.claim_id,
            "status": DispositionStatus.CONTINUE_WITH_PERMITTED_WORK,
            "reason": "No screening flags require human review.",
            "adverse_action_permitted": False,
        }

    unresolved = [
        flag for flag in flags
        if flag.flag_id not in review_by_flag
        or review_by_flag[flag.flag_id].status != ReviewStatus.COMPLETED
    ]

    if unresolved:
        return {
            "claim_id": packet.claim_id,
            "status": DispositionStatus.HOLD_FOR_HUMAN,
            "reason": "One or more screening flags lack a completed human review.",
            "adverse_action_permitted": False,
        }

    decisions = [
        review_by_flag[flag.flag_id].decision
        for flag in flags
    ]

    if any(
        decision == ReviewDecision.NEEDS_MORE_INFORMATION
        for decision in decisions
    ):
        return {
            "claim_id": packet.claim_id,
            "status": DispositionStatus.HOLD_FOR_HUMAN,
            "reason": "A reviewer requested additional information.",
            "adverse_action_permitted": False,
        }

    if all(
        decision == ReviewDecision.NOT_CONFIRMED
        for decision in decisions
    ):
        return {
            "claim_id": packet.claim_id,
            "status": DispositionStatus.CONTINUE_WITH_PERMITTED_WORK,
            "reason": "All screening flags were dismissed by human reviewers.",
            "adverse_action_permitted": False,
        }

    if all(
        decision == ReviewDecision.CONFIRMED
        for decision in decisions
    ):
        return {
            "claim_id": packet.claim_id,
            "status": DispositionStatus.ADVERSE_ACTION_CONFIRMED,
            "reason": "All screening flags were explicitly confirmed by human reviewers.",
            "adverse_action_permitted": True,
        }

    return {
        "claim_id": packet.claim_id,
        "status": DispositionStatus.HOLD_FOR_HUMAN,
        "reason": "Human review decisions are mixed and require further handling.",
        "adverse_action_permitted": False,
    }


def authorize_adverse_action(
    packet: ClaimPacket,
    flags: list[ReviewFlag],
    reviews: list[HumanReview],
) -> tuple[bool, str]:
    """Check whether an adverse action has explicit human authorization."""

    if not flags:
        return False, "No evidence-linked screening flags exist."

    for flag in flags:
        if flag.claim_id != packet.claim_id:
            return False, "A screening flag belongs to another claim."

        if not flag.evidence:
            return False, "A screening flag has no supporting evidence."

    for review in reviews:
        if review.claim_id != packet.claim_id:
            return False, "A human review belongs to another claim."

    review_by_flag = {review.flag_id: review for review in reviews}

    for flag in flags:
        review = review_by_flag.get(flag.flag_id)

        if review is None:
            return False, f"Flag {flag.flag_id} has no human review."

        if review.status != ReviewStatus.COMPLETED:
            return False, f"Flag {flag.flag_id} has no completed human review."

        if review.decision != ReviewDecision.CONFIRMED:
            return False, (
                f"Flag {flag.flag_id} was not explicitly confirmed "
                "by a human reviewer."
            )

        if not review.reason or len(review.reason.strip()) < 5:
            return False, f"Flag {flag.flag_id} has no valid review reason."

    return True, "All flags have evidence and explicit completed human confirmation."