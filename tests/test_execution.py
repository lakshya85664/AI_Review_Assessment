"""Tests for durable simulated adverse-action execution."""

import json
from pathlib import Path

import pytest

from claims_review.ai_screen import screen_claim
from claims_review.execution import (
    ExecutionConflictError,
    ExecutionError,
    ExecutionInProgressError,
    ExecutionLedger,
)
from claims_review.models import (
    ClaimPacket,
    ReviewDecision,
    ReviewerPrincipal,
)
from claims_review.reviewer_queue import ReviewerQueue


@pytest.fixture
def packet():
    path = Path("examples/claim_packet.json")
    return ClaimPacket.model_validate(
        json.loads(path.read_text(encoding="utf-8"))
    )


@pytest.fixture
def authorized_case(packet):
    flags = screen_claim(packet)

    reviewer = ReviewerPrincipal(
        reviewer_id="execution-reviewer",
        tenant_id=packet.tenant_id,
        role="claim_specialist",
        authenticated=True,
        scopes=["claims:review"],
    )

    queue = ReviewerQueue()
    reviews = []

    for flag in flags:
        queue.enqueue(flag)
        reviews.append(
            queue.submit_review(
                packet=packet,
                flag=flag,
                reviewer=reviewer,
                decision=ReviewDecision.CONFIRMED,
                reason="Evidence reviewed and confirmed by specialist.",
            )
        )

    return flags, reviews


def test_execution_requires_human_authorization(tmp_path, packet):
    ledger = ExecutionLedger(tmp_path / "executions")
    flags = screen_claim(packet)

    with pytest.raises(ExecutionError, match="authorization gate"):
        ledger.execute_simulated(
            packet,
            flags,
            [],
            "execution-key-001",
        )


def test_authorized_simulation_is_recorded(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    record = ledger.execute_simulated(
        packet,
        flags,
        reviews,
        "execution-key-002",
    )

    assert record["status"] == "completed"
    assert record["result"]["mode"] == "simulation_only"
    assert record["result"]["external_action_performed"] is False


def test_repeated_execution_returns_same_receipt(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    first = ledger.execute_simulated(
        packet, flags, reviews, "execution-key-003"
    )
    second = ledger.execute_simulated(
        packet, flags, reviews, "execution-key-003"
    )

    assert first == second


def test_reused_key_with_different_input_is_rejected(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    ledger.execute_simulated(
        packet, flags, reviews, "execution-key-004"
    )

    changed_packet = packet.model_copy(
        update={"summary": "Changed synthetic claim summary."}
    )

    with pytest.raises(ExecutionConflictError):
        ledger.execute_simulated(
            changed_packet,
            flags,
            reviews,
            "execution-key-004",
        )


def test_in_progress_execution_is_not_repeated(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    ledger.begin(
        packet,
        flags,
        reviews,
        "execution-key-005",
    )

    with pytest.raises(ExecutionInProgressError):
        ledger.execute_simulated(
            packet,
            flags,
            reviews,
            "execution-key-005",
        )


def test_completed_receipt_survives_new_ledger_instance(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    root = tmp_path / "executions"

    first_ledger = ExecutionLedger(root)
    first = first_ledger.execute_simulated(
        packet, flags, reviews, "execution-key-006"
    )

    second_ledger = ExecutionLedger(root)
    second = second_ledger.get_record("execution-key-006")

    assert second == first
    assert second["status"] == "completed"


def test_invalid_execution_key_is_rejected(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    with pytest.raises(ValueError):
        ledger.execute_simulated(packet, flags, reviews, "short")


def test_completed_execution_cannot_be_completed_again(
    tmp_path, packet, authorized_case
):
    flags, reviews = authorized_case
    ledger = ExecutionLedger(tmp_path / "executions")

    ledger.execute_simulated(
        packet, flags, reviews, "execution-key-008"
    )

    # Completing an already completed record is idempotent.
    result = ledger.complete_simulation(
        packet, "execution-key-008"
    )

    assert result["status"] == "completed"
    assert result["result"]["external_action_performed"] is False