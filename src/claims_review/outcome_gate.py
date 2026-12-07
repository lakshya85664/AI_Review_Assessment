"""Human authorization gate for adverse claim outcomes."""

from claims_review.disposition import authorize_adverse_action
from claims_review.models import ClaimPacket, HumanReview, ReviewFlag


class AdverseActionBlockedError(Exception):
    """Raised when an adverse action lacks human authorization."""


def require_adverse_action_authorization(
    packet: ClaimPacket,
    flags: list[ReviewFlag],
    reviews: list[HumanReview],
) -> str:
    """Return the claim ID only when the human authorization gate passes."""

    permitted, reason = authorize_adverse_action(
        packet=packet,
        flags=flags,
        reviews=reviews,
    )

    if not permitted:
        raise AdverseActionBlockedError(reason)

    return packet.claim_id