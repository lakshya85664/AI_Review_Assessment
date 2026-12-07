"""Durable idempotency ledger for simulated adverse-action execution."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from claims_review.disposition import authorize_adverse_action
from claims_review.models import ClaimPacket, HumanReview, ReviewFlag


class ExecutionError(Exception):
    """Base exception for execution ledger errors."""


class ExecutionConflictError(ExecutionError):
    """Raised when an idempotency key is reused for different input."""


class ExecutionInProgressError(ExecutionError):
    """Raised when an earlier execution has an uncertain outcome."""


class ExecutionLedger:
    """Record simulated actions without repeating uncertain executions."""

    def __init__(self, root: str | Path = "evidence/executions"):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _key_digest(idempotency_key: str) -> str:
        if not idempotency_key or len(idempotency_key.strip()) < 8:
            raise ValueError("Execution idempotency key must contain at least 8 characters.")

        return hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(
        packet: ClaimPacket,
        flags: list[ReviewFlag],
        reviews: list[HumanReview],
    ) -> str:
        """Create a fingerprint from the complete claim and review input."""

        payload = {
            "packet": packet.model_dump(mode="json"),
            "flags": [
                flag.model_dump(mode="json")
                for flag in sorted(flags, key=lambda item: item.flag_id)
            ],
            "reviews": [
                review.model_dump(mode="json")
                for review in sorted(reviews, key=lambda item: item.flag_id)
            ],
        }

        canonical = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    def _path(self, idempotency_key: str) -> Path:
        digest = self._key_digest(idempotency_key)
        return self.root / f"{digest}.json"

    @staticmethod
    def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                delete=False,
            ) as temporary_file:
                json.dump(payload, temporary_file, indent=2)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
                temporary_path = Path(temporary_file.name)

            os.replace(temporary_path, path)

        except OSError as exc:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

            raise ExecutionError(
                "Could not safely persist the execution record."
            ) from exc

    def _read(self, path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ExecutionError(
                "The execution record is unreadable."
            ) from exc

        if not isinstance(payload, dict):
            raise ExecutionError("The execution record has an invalid format.")

        return payload

    def begin(
        self,
        packet: ClaimPacket,
        flags: list[ReviewFlag],
        reviews: list[HumanReview],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Persist an in-progress record after checking human authorization."""

        permitted, reason = authorize_adverse_action(
            packet=packet,
            flags=flags,
            reviews=reviews,
        )

        if not permitted:
            raise ExecutionError(
                f"Execution blocked by the human authorization gate: {reason}"
            )

        path = self._path(idempotency_key)
        fingerprint = self._fingerprint(packet, flags, reviews)
        existing = self._read(path)

        if existing is not None:
            if existing.get("fingerprint") != fingerprint:
                raise ExecutionConflictError(
                    "This idempotency key was already used for different input."
                )

            if existing.get("status") == "completed":
                return existing

            if existing.get("status") == "in_progress":
                raise ExecutionInProgressError(
                    "An earlier execution has an uncertain outcome. "
                    "Do not retry automatically; reconcile it first."
                )

            raise ExecutionError("The existing execution record has an unknown status.")

        record = {
            "claim_id": packet.claim_id,
            "status": "in_progress",
            "fingerprint": fingerprint,
            "created_at": self._now(),
            "updated_at": self._now(),
            "action": "simulated_adverse_action",
            "result": None,
        }

        self._atomic_write(path, record)
        return record

    def complete_simulation(
        self,
        packet: ClaimPacket,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Mark a previously started simulation as completed.

        This records a simulated outcome only. It does not call an external
        insurer, reject a real claim, issue a payment, or modify a real system.
        """

        path = self._path(idempotency_key)
        record = self._read(path)

        if record is None:
            raise ExecutionError("No in-progress execution record exists.")

        if record.get("claim_id") != packet.claim_id:
            raise ExecutionConflictError("Execution claim ID does not match.")

        if record.get("status") == "completed":
            return record

        if record.get("status") != "in_progress":
            raise ExecutionError("Execution record cannot be completed.")

        record["status"] = "completed"
        record["updated_at"] = self._now()
        record["result"] = {
            "mode": "simulation_only",
            "outcome": "simulated_action_recorded",
            "external_action_performed": False,
        }

        self._atomic_write(path, record)
        return record

    def execute_simulated(
        self,
        packet: ClaimPacket,
        flags: list[ReviewFlag],
        reviews: list[HumanReview],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Run the guarded simulation with durable duplicate protection."""

        existing = self._read(self._path(idempotency_key))

        if existing is not None:
            fingerprint = self._fingerprint(packet, flags, reviews)

            if existing.get("fingerprint") != fingerprint:
                raise ExecutionConflictError(
                    "This idempotency key was already used for different input."
                )

            if existing.get("status") == "completed":
                return existing

            if existing.get("status") == "in_progress":
                raise ExecutionInProgressError(
                    "An earlier execution has an uncertain outcome. "
                    "Do not retry automatically; reconcile it first."
                )

        self.begin(
            packet=packet,
            flags=flags,
            reviews=reviews,
            idempotency_key=idempotency_key,
        )

        return self.complete_simulation(
            packet=packet,
            idempotency_key=idempotency_key,
        )

    def get_record(self, idempotency_key: str) -> dict[str, Any] | None:
        """Retrieve an execution record without changing it."""

        return self._read(self._path(idempotency_key))