
import json
from pathlib import Path

from claims_review.ai_screen import screen_claim
from claims_review.evidence_flags import validate_flags
from claims_review.models import ClaimPacket, FlagSeverity
from claims_review.triage import prioritize_flags, summarize_flags


ROOT = Path(__file__).resolve().parents[1]


def load_demo_claim():
    data = json.loads(
        (ROOT / "examples" / "claim_packet.json").read_text(
            encoding="utf-8"
        )
    )
    return ClaimPacket.model_validate(data)


def test_screening_detects_missing_medical_report():
    packet = load_demo_claim()

    flags = screen_claim(packet)

    missing_flags = [
        flag for flag in flags
        if flag.category == "missing_document"
    ]

    assert len(missing_flags) == 1
    assert "medical_report" in missing_flags[0].description
    assert missing_flags[0].severity == FlagSeverity.HIGH


def test_screening_detects_incident_date_inconsistency():
    packet = load_demo_claim()

    flags = screen_claim(packet)

    date_flags = [
        flag for flag in flags
        if flag.flag_id.endswith("-DATE-INCIDENT")
    ]

    assert len(date_flags) == 1
    assert len(date_flags[0].evidence) == 2


def test_screening_detects_later_document_date():
    packet = load_demo_claim()

    flags = screen_claim(packet)

    document_date_flags = [
        flag for flag in flags
        if flag.flag_id.endswith("-DATE-DOC-002")
    ]

    assert len(document_date_flags) == 1


def test_all_flags_are_evidence_linked_and_schema_valid():
    packet = load_demo_claim()

    flags = screen_claim(packet)
    validated = validate_flags(flags, packet)

    assert len(validated) == len(flags)

    for flag in validated:
        assert flag.claim_id == packet.claim_id
        assert len(flag.evidence) > 0


def test_flags_are_prioritized_by_severity():
    packet = load_demo_claim()

    flags = screen_claim(packet)
    ordered = prioritize_flags(flags)

    severity_values = [
        {"high": 1, "medium": 2, "low": 3}[flag.severity.value]
        for flag in ordered
    ]

    assert severity_values == sorted(severity_values)


def test_flag_summary_counts_are_correct():
    packet = load_demo_claim()

    flags = screen_claim(packet)
    summary = summarize_flags(flags)

    assert summary["total"] == len(flags)
    assert summary["high"] >= 1
    assert summary["medium"] >= 1


def test_clean_claim_produces_no_flags():
    packet = load_demo_claim()

    packet.incident_date = packet.submitted_at.replace(
        day=packet.submitted_at.day - 1
    )

    packet.documents = [
        document.model_copy(
            update={
                "received": True,
                "document_date": packet.submitted_at,
            }
        )
        for document in packet.documents
    ]

    flags = screen_claim(packet)

    assert flags == []
