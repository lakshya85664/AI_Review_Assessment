
"""Rerunnable end-to-end synthetic claim review demonstration."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_review.execution import ExecutionLedger
from claims_review.models import (
    ClaimPacket,
    HumanReview,
    ReviewDecision,
    ReviewFlag,
    ReviewerPrincipal,
)
from claims_review.storage import WorkflowStore
from claims_review.workflow import ClaimReviewWorkflow


def load_packet() -> ClaimPacket:
    path = ROOT / "examples" / "claim_packet.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return ClaimPacket.model_validate(data)


def run_demo() -> None:
    print("=" * 65)
    print("AI CLAIM REVIEW SYSTEM - END-TO-END DEMO")
    print("SYNTHETIC DATA - NO REAL CLAIM ACTIONS")
    print("=" * 65)

    packet = load_packet()
    evidence_root = ROOT / "evidence" / "demo"
    store = WorkflowStore(evidence_root)
    workflow = ClaimReviewWorkflow(store=store)

    # Resume an existing workflow instead of creating duplicate reviews.
    existing_state = workflow.get_state(packet.claim_id)

    if existing_state is not None:
        state = workflow.recover(packet.claim_id)
        print("\nExisting workflow found. Resuming saved state.")
    else:
        state = workflow.start(
            packet,
            idempotency_key="demo-claim-request-001",
        )
        print("\nNew workflow created.")

    print("\n1. AI SCREENING")
    print("-" * 65)
    print(f"Claim ID: {packet.claim_id}")
    print(f"Generated flags: {len(state['flags'])}")

    for flag in state["flags"]:
        print(
            f"- [{flag['severity'].upper()}] "
            f"{flag['category']}: {flag['description']}"
        )

    print("\n2. HUMAN REVIEW")
    print("-" * 65)

    reviewer = ReviewerPrincipal(
        reviewer_id="demo-reviewer-001",
        tenant_id=packet.tenant_id,
        role="claim_specialist",
        authenticated=True,
        scopes=["claims:review"],
    )

    reviewed_flag_ids = {
        review["flag_id"] for review in state["reviews"]
    }

    for flag in state["flags"]:
        if flag["flag_id"] in reviewed_flag_ids:
            print(f"Already reviewed; skipping: {flag['flag_id']}")
            continue

        state = workflow.submit_review(
            claim_id=packet.claim_id,
            reviewer=reviewer,
            flag_id=flag["flag_id"],
            decision=ReviewDecision.CONFIRMED,
            reason="Synthetic demonstration review completed.",
        )
        print(f"Reviewed: {flag['flag_id']}")

    # Reload the latest persisted state.
    state = workflow.get_state(packet.claim_id)

    print("\n3. CLAIM DISPOSITION")
    print("-" * 65)
    print(f"Disposition: {state['disposition']}")
    print(f"Explanation: {state['explanation']}")

    print("\n4. SIMULATED ADVERSE-ACTION GATE")
    print("-" * 65)

    flags = [
        ReviewFlag.model_validate(item)
        for item in state["flags"]
    ]
    reviews = [
        HumanReview.model_validate(item)
        for item in state["reviews"]
    ]

    ledger = ExecutionLedger(ROOT / "evidence" / "executions")

    receipt = ledger.execute_simulated(
        packet=packet,
        flags=flags,
        reviews=reviews,
        idempotency_key="demo-execution-claim-001",
    )

    print(f"Execution status: {receipt['status']}")
    print(f"Execution mode: {receipt['result']['mode']}")
    print(
        "External action performed: "
        f"{receipt['result']['external_action_performed']}"
    )

    print("\n5. PERSISTENCE")
    print("-" * 65)
    print(
        "Snapshot: "
        f"{store.snapshots_dir / (packet.claim_id + '.json')}"
    )
    print(f"Audit directory: {store.audit_dir}")

    print("\n" + "=" * 65)
    print("DEMONSTRATION COMPLETED")
    print("No real insurance action was performed.")
    print("=" * 65)


if __name__ == "__main__":
    run_demo()
