"""Tests for persistent workflow storage."""

import json

import pytest

from claims_review.storage import (
    WorkflowStorageError,
    WorkflowStore,
)


def test_snapshot_can_be_saved_and_reloaded(tmp_path):
    store = WorkflowStore(tmp_path)

    state = {
        "status": "screened",
        "flags": [{"flag_id": "CLM-100-MISSING-DOC"}],
        "reviews": [],
    }

    store.save_snapshot("CLM-100", state)

    loaded = store.load_snapshot("CLM-100")

    assert loaded == state


def test_missing_snapshot_returns_none(tmp_path):
    store = WorkflowStore(tmp_path)

    assert store.load_snapshot("CLM-UNKNOWN") is None


def test_snapshot_is_valid_json(tmp_path):
    store = WorkflowStore(tmp_path)

    store.save_snapshot("CLM-101", {"status": "pending"})

    path = tmp_path / "snapshots" / "CLM-101.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["claim_id"] == "CLM-101"
    assert payload["state"]["status"] == "pending"


def test_audit_events_are_appended(tmp_path):
    store = WorkflowStore(tmp_path)

    store.append_audit_event(
        "CLM-102",
        "screening_completed",
        {"flag_count": 2},
    )

    store.append_audit_event(
        "CLM-102",
        "human_review_completed",
        {"decision": "confirmed"},
    )

    events = store.read_audit_events("CLM-102")

    assert len(events) == 2
    assert events[0]["event_type"] == "screening_completed"
    assert events[1]["event_type"] == "human_review_completed"


def test_audit_event_does_not_include_claimant_identifier(tmp_path):
    store = WorkflowStore(tmp_path)

    store.append_audit_event(
        "CLM-103",
        "screening_completed",
        {"flag_count": 1},
    )

    path = tmp_path / "audit" / "CLM-103.jsonl"
    content = path.read_text(encoding="utf-8")

    assert "claimant_ref" not in content
    assert "claimant_name" not in content


def test_invalid_claim_id_is_rejected(tmp_path):
    store = WorkflowStore(tmp_path)

    with pytest.raises(ValueError):
        store.save_snapshot("../unsafe", {"status": "pending"})


def test_corrupted_snapshot_raises_storage_error(tmp_path):
    store = WorkflowStore(tmp_path)

    path = tmp_path / "snapshots" / "CLM-104.json"
    path.write_text("{invalid-json", encoding="utf-8")

    with pytest.raises(WorkflowStorageError):
        store.load_snapshot("CLM-104")