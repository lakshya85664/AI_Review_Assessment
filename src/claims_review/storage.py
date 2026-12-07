"""Persistent JSON storage for claim review workflows."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class WorkflowStorageError(Exception):
    """Raised when workflow state cannot be safely stored."""


class WorkflowStore:
    """Store workflow snapshots and append-only audit events."""

    def __init__(self, root: str | Path = "evidence"):
        self.root = Path(root)
        self.snapshots_dir = self.root / "snapshots"
        self.audit_dir = self.root / "audit"

        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self.audit_dir.mkdir(parents=True, exist_ok=True)

    def _snapshot_path(self, claim_id: str) -> Path:
        safe_id = self._safe_claim_id(claim_id)
        return self.snapshots_dir / f"{safe_id}.json"

    def _audit_path(self, claim_id: str) -> Path:
        safe_id = self._safe_claim_id(claim_id)
        return self.audit_dir / f"{safe_id}.jsonl"

    @staticmethod
    def _safe_claim_id(claim_id: str) -> str:
        if (
            not claim_id
            or not claim_id.replace("-", "").replace("_", "").isalnum()
        ):
            raise ValueError("Claim ID contains unsupported characters.")

        return claim_id

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        """Write a complete file before replacing the destination."""

        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                delete=False,
            ) as temporary_file:
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
                temporary_path = Path(temporary_file.name)

            os.replace(temporary_path, path)

        except OSError as exc:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

            raise WorkflowStorageError(
                f"Could not safely write {path.name}."
            ) from exc

    def save_snapshot(
        self,
        claim_id: str,
        state: dict[str, Any],
    ) -> Path:
        """Persist a complete workflow snapshot."""

        payload = {
            "claim_id": claim_id,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "state": state,
        }

        path = self._snapshot_path(claim_id)

        self._atomic_write(
            path,
            json.dumps(payload, indent=2, ensure_ascii=False),
        )

        return path

    def load_snapshot(self, claim_id: str) -> dict[str, Any] | None:
        """Load a previously saved workflow snapshot."""

        path = self._snapshot_path(claim_id)

        if not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkflowStorageError(
                f"Could not read snapshot for claim {claim_id}."
            ) from exc

        if payload.get("claim_id") != claim_id:
            raise WorkflowStorageError("Snapshot claim ID mismatch.")

        state = payload.get("state")

        if not isinstance(state, dict):
            raise WorkflowStorageError("Snapshot state is invalid.")

        return state

    def append_audit_event(
        self,
        claim_id: str,
        event_type: str,
        details: dict[str, Any],
    ) -> Path:
        """Append a timestamped event without claimant identifiers."""

        if not event_type or not isinstance(details, dict):
            raise ValueError("Audit event type and details are required.")

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "claim_id": claim_id,
            "event_type": event_type,
            "details": details,
        }

        path = self._audit_path(claim_id)
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            with path.open("a", encoding="utf-8") as audit_file:
                audit_file.write(
                    json.dumps(event, ensure_ascii=False) + "\n"
                )
                audit_file.flush()
                os.fsync(audit_file.fileno())
        except OSError as exc:
            raise WorkflowStorageError(
                f"Could not append audit event for {claim_id}."
            ) from exc

        return path

    def read_audit_events(self, claim_id: str) -> list[dict[str, Any]]:
        """Read the audit events for a claim."""

        path = self._audit_path(claim_id)

        if not path.exists():
            return []

        events = []

        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    events.append(json.loads(line))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkflowStorageError(
                f"Could not read audit events for {claim_id}."
            ) from exc

        return events