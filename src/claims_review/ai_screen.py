
"""Deterministic automated screening for synthetic insurance claims."""

from claims_review.models import (
    ClaimPacket,
    EvidenceReference,
    FlagSeverity,
    FlagStatus,
    ReviewFlag,
)


def screen_claim(packet: ClaimPacket) -> list[ReviewFlag]:
    """Inspect a claim packet and return evidence-linked review flags."""

    flags: list[ReviewFlag] = []

    received_types = {
        document.document_type
        for document in packet.documents
        if document.received
    }

    required_types = packet.metadata.get("required_documents", [])

    # Check 1: Required documents are missing.
    for document_type in sorted(required_types):
        if document_type not in received_types:
            flag = ReviewFlag(
                flag_id=f"{packet.claim_id}-MISSING-{document_type}",
                claim_id=packet.claim_id,
                category="missing_document",
                severity=FlagSeverity.HIGH,
                description=f"Required document '{document_type}' has not been received.",
                evidence=[
                    EvidenceReference(
                        source_field=f"documents.{document_type}.received",
                        observed_value="false",
                        explanation=(
                            f"The claim policy lists '{document_type}' as required, "
                            "but no received document of this type was found."
                        ),
                    )
                ],
                status=FlagStatus.PENDING,
            )
            flags.append(flag)

    # Check 2: Incident date must not be after claim submission.
    if packet.incident_date > packet.submitted_at:
        flags.append(
            ReviewFlag(
                flag_id=f"{packet.claim_id}-DATE-INCIDENT",
                claim_id=packet.claim_id,
                category="date_inconsistency",
                severity=FlagSeverity.HIGH,
                description=(
                    "The incident date is later than the claim submission date."
                ),
                evidence=[
                    EvidenceReference(
                        source_field="incident_date",
                        observed_value=packet.incident_date.isoformat(),
                        explanation=(
                            "The incident date occurs after the recorded "
                            "claim submission date."
                        ),
                    ),
                    EvidenceReference(
                        source_field="submitted_at",
                        observed_value=packet.submitted_at.isoformat(),
                        explanation=(
                            "The claim submission date is earlier than "
                            "the recorded incident date."
                        ),
                    ),
                ],
                status=FlagStatus.PENDING,
            )
        )

    # Check 3: A received document should not be dated after submission.
    for document in packet.documents:
        if (
            document.received
            and document.document_date is not None
            and document.document_date > packet.submitted_at
        ):
            flags.append(
                ReviewFlag(
                    flag_id=f"{packet.claim_id}-DATE-{document.document_id}",
                    claim_id=packet.claim_id,
                    category="date_inconsistency",
                    severity=FlagSeverity.MEDIUM,
                    description=(
                        f"Document '{document.document_id}' has a date "
                        "later than the claim submission date."
                    ),
                    evidence=[
                        EvidenceReference(
                            source_field=(
                                f"documents.{document.document_id}.document_date"
                            ),
                            observed_value=document.document_date.isoformat(),
                            explanation=(
                                "The document date is later than the "
                                "recorded claim submission date."
                            ),
                        ),
                        EvidenceReference(
                            source_field="submitted_at",
                            observed_value=packet.submitted_at.isoformat(),
                            explanation=(
                                "The recorded claim submission date is "
                                "earlier than the document date."
                            ),
                        ),
                    ],
                    status=FlagStatus.PENDING,
                )
            )

    return flags
