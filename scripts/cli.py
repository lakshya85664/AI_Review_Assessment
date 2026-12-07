
"""Command-line tools for inspecting the synthetic AI review assessment."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS_DIR = ROOT / "evidence" / "demo" / "snapshots"
AUDIT_DIR = ROOT / "evidence" / "demo" / "audit"


def show_status(claim_id: str) -> int:
    snapshot_path = SNAPSHOTS_DIR / f"{claim_id}.json"

    if not snapshot_path.exists():
        print(f"ERROR: Snapshot not found for claim: {claim_id}")
        print(f"Expected file: {snapshot_path}")
        return 1

    try:
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        state = data["state"]
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"ERROR: Could not read snapshot: {exc}")
        return 1

    print("=" * 60)
    print("CLAIM REVIEW STATUS")
    print("=" * 60)
    print(f"Claim ID:          {state.get('claim_id')}")
    print(f"Tenant ID:         {state.get('tenant_id')}")
    print(f"Workflow status:   {state.get('workflow_status')}")
    print(f"Disposition:       {state.get('disposition')}")
    print(f"Explanation:       {state.get('explanation')}")

    flags = state.get("flags", [])
    reviews = state.get("reviews", [])

    print(f"\nScreening flags:   {len(flags)}")
    for flag in flags:
        print(
            f"- {flag.get('flag_id')} | "
            f"{flag.get('severity')} | "
            f"{flag.get('status')}"
        )

    print(f"\nHuman reviews:     {len(reviews)}")
    for review in reviews:
        print(
            f"- {review.get('flag_id')} | "
            f"{review.get('decision')} | "
            f"reviewer={review.get('reviewer_id')}"
        )

    print(
        "\nAdverse action executed: "
        f"{state.get('adverse_action_executed')}"
    )
    print("=" * 60)
    return 0


def show_audit(claim_id: str) -> int:
    audit_path = AUDIT_DIR / f"{claim_id}.jsonl"

    if not audit_path.exists():
        print(f"ERROR: Audit log not found for claim: {claim_id}")
        print(f"Expected file: {audit_path}")
        return 1

    print("=" * 60)
    print(f"AUDIT EVENTS — {claim_id}")
    print("=" * 60)

    try:
        lines = audit_path.read_text(encoding="utf-8").splitlines()
        if not lines:
            print("The audit log is empty.")
            return 0

        for number, line in enumerate(lines, start=1):
            try:
                event = json.loads(line)
                print(f"\nEvent {number}:")
                print(json.dumps(event, indent=2, ensure_ascii=False))
            except json.JSONDecodeError:
                print(f"\nEvent {number}: Invalid JSON record")
                print(line)

    except OSError as exc:
        print(f"ERROR: Could not read audit log: {exc}")
        return 1

    print("\n" + "=" * 60)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="CLI for the synthetic AI claim review assessment."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    status_parser = subparsers.add_parser(
        "status",
        help="Display a saved claim workflow snapshot.",
    )
    status_parser.add_argument("--claim-id", required=True)

    audit_parser = subparsers.add_parser(
        "audit",
        help="Display saved audit events for a claim.",
    )
    audit_parser.add_argument("--claim-id", required=True)

    subparsers.add_parser(
        "demo",
        help="Run the end-to-end synthetic demonstration.",
    )

    args = parser.parse_args()

    if args.command == "status":
        return show_status(args.claim_id)

    if args.command == "audit":
        return show_audit(args.claim_id)

    if args.command == "demo":
        from run_demo import run_demo

        run_demo()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
