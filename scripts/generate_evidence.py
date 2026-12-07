
"""Run the complete test suite and save assessment evidence."""

import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TEST_EVIDENCE_DIR = ROOT / "evidence" / "tests"
REPORTS_DIR = ROOT / "reports"

TEST_EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    command = [sys.executable, "-m", "pytest", "-q"]

    print("=" * 65)
    print("AI REVIEW ASSESSMENT - EVIDENCE GENERATION")
    print("=" * 65)
    print("Running complete automated test suite...\n")

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    output = result.stdout
    if result.stderr:
        output += "\n--- STDERR ---\n" + result.stderr

    print(output)

    test_output_path = TEST_EVIDENCE_DIR / "pytest_latest.txt"
    test_output_path.write_text(output, encoding="utf-8")

    passed = 0
    failed = 0
    errors = 0
    skipped = 0

    summary_match = re.search(
        r"(\d+) passed"
        r"(?:,\s*(\d+) failed)?"
        r"(?:,\s*(\d+) error)?"
        r"(?:,\s*(\d+) skipped)?",
        output,
    )

    if summary_match:
        passed = int(summary_match.group(1))
        failed = int(summary_match.group(2) or 0)
        errors = int(summary_match.group(3) or 0)
        skipped = int(summary_match.group(4) or 0)

    status = "passed" if result.returncode == 0 else "failed"

    summary = {
        "assessment": "AI Review Assessment",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "command": "python -m pytest -q",
        "return_code": result.returncode,
        "tests_passed": passed,
        "tests_failed": failed,
        "tests_with_errors": errors,
        "tests_skipped": skipped,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "test_output_file": "evidence/tests/pytest_latest.txt",
    }

    summary_path = REPORTS_DIR / "evidence_generation_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("EVIDENCE GENERATION SUMMARY")
    print("=" * 65)
    print(json.dumps(summary, indent=2))
    print("\nSaved files:")
    print(f"- {test_output_path}")
    print(f"- {summary_path}")
    print("=" * 65)

    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
