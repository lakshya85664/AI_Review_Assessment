
"""Evidence validation and flag serialization."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from claims_review.models import ClaimPacket, ReviewFlag


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "schemas" / "review_flag.schema.json"


def load_flag_schema() -> dict:
    """Load the review flag JSON Schema."""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_flag(flag: ReviewFlag, packet: ClaimPacket) -> None:
    """Validate a flag's schema, claim association, and evidence."""

    if flag.claim_id != packet.claim_id:
        raise ValueError("Flag claim_id does not match the supplied claim.")

    if not flag.evidence:
        raise ValueError("A review flag must contain evidence.")

    schema = load_flag_schema()
    validator = Draft202012Validator(schema)

    errors = list(validator.iter_errors(flag.model_dump(mode="json")))

    if errors:
        messages = "; ".join(error.message for error in errors)
        raise ValueError(f"Review flag schema validation failed: {messages}")


def validate_flags(
    flags: list[ReviewFlag],
    packet: ClaimPacket,
) -> list[ReviewFlag]:
    """Validate all flags and return them unchanged."""
    for flag in flags:
        validate_flag(flag, packet)

    return flags


def flags_to_json(flags: list[ReviewFlag]) -> str:
    """Serialize flags into readable JSON."""
    return json.dumps(
        [flag.model_dump(mode="json") for flag in flags],
        indent=2,
    )
