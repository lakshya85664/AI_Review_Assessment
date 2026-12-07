
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import validate
from pydantic import ValidationError

from claims_review.models import (
    ClaimPacket,
    FlagSeverity,
    FlagStatus,
    ReviewFlag,
)


ROOT = Path(__file__).resolve().parents[1]


def test_claim_packet_loads_from_synthetic_fixture():
    data = json.loads(
        (ROOT / "examples" / "claim_packet.json").read_text(
            encoding="utf-8"
        )
    )

    packet = ClaimPacket.model_validate(data)

    assert packet.claim_id == "CLM-DEMO-1001"
    assert packet.tenant_id == "TENANT-DEMO-01"
    assert len(packet.documents) == 3


def test_claim_packet_rejects_unknown_fields():
    data = {
        "claim_id": "CLM-1",
        "tenant_id": "TENANT-1",
        "claimant_ref": "SYNTHETIC-1",
        "claim_type": "health",
        "incident_date": "2026-11-18T10:00:00Z",
        "submitted_at": "2026-11-15T12:00:00Z",
        "summary": "Synthetic claim",
        "unexpected_field": "not allowed"
    }

    with pytest.raises(ValidationError):
        ClaimPacket.model_validate(data)


def test_claim_packet_requires_timezone():
    data = {
        "claim_id": "CLM-1",
        "tenant_id": "TENANT-1",
        "claimant_ref": "SYNTHETIC-1",
        "claim_type": "health",
        "incident_date": "2026-11-18T10:00:00",
        "submitted_at": "2026-11-15T12:00:00Z",
        "summary": "Synthetic claim"
    }

    with pytest.raises(ValidationError):
        ClaimPacket.model_validate(data)


def test_review_flag_matches_json_schema():
    schema = json.loads(
        (ROOT / "schemas" / "review_flag.schema.json").read_text(
            encoding="utf-8"
        )
    )

    flag = ReviewFlag(
        flag_id="FLAG-001",
        claim_id="CLM-DEMO-1001",
        category="missing_document",
        severity=FlagSeverity.HIGH,
        description="Medical report is missing.",
        evidence=[
            {
                "source_field": "documents.medical_report.received",
                "observed_value": "false",
                "explanation": "The required medical report was not received."
            }
        ],
        status=FlagStatus.PENDING
    )

    validate(instance=flag.model_dump(mode="json"), schema=schema)


def test_policy_requires_human_review():
    policy = yaml.safe_load(
        (ROOT / "policies" / "adverse_action.yaml").read_text(
            encoding="utf-8"
        )
    )

    assert policy["human_review"]["required_for_adverse_action"] is True
    assert policy["adverse_action"]["require_explicit_human_confirmation"] is True
    assert policy["review_behavior"]["allow_ai_only_confirmation"] is False
