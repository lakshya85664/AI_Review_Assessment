
"""Prioritize evidence-linked review flags."""

from claims_review.models import FlagSeverity, ReviewFlag


SEVERITY_ORDER = {
    FlagSeverity.HIGH: 1,
    FlagSeverity.MEDIUM: 2,
    FlagSeverity.LOW: 3,
}


def prioritize_flags(flags: list[ReviewFlag]) -> list[ReviewFlag]:
    """Return flags ordered by severity, then by flag ID."""

    return sorted(
        flags,
        key=lambda flag: (
            SEVERITY_ORDER[flag.severity],
            flag.flag_id,
        ),
    )


def summarize_flags(flags: list[ReviewFlag]) -> dict:
    """Return a count summary of the generated flags."""

    return {
        "total": len(flags),
        "high": sum(
            flag.severity == FlagSeverity.HIGH for flag in flags
        ),
        "medium": sum(
            flag.severity == FlagSeverity.MEDIUM for flag in flags
        ),
        "low": sum(
            flag.severity == FlagSeverity.LOW for flag in flags
        ),
    }
