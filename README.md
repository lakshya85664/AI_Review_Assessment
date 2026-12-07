# AI Review Assessment — Human-Supervised Insurance Claim Review

## 1. Project Overview

The AI Review Assessment implements a synthetic insurance claim review pipeline that combines automated screening with mandatory human supervision.

The system identifies potential claim inconsistencies, creates evidence-linked review flags, routes those flags through a human-review workflow, and evaluates whether an adverse-action disposition is permitted.

The project demonstrates how AI-assisted systems can support high-stakes workflows without allowing automated screening results to independently trigger real-world adverse actions.

**Important:** This is an educational demonstration using synthetic data. It does not connect to an insurance provider, process real claims, or perform external actions.

## 2. Objectives

- Detect missing required claim documents.
- Identify incident-date and document-date inconsistencies.
- Generate structured, evidence-linked screening flags.
- Prioritize flags according to severity.
- Enforce reviewer authentication, authorization, tenant boundaries, and review requirements.
- Prevent self-review and duplicate decisions.
- Handle pending reviews, timeouts, and recovery.
- Require explicit human confirmation before an adverse-action disposition.
- Persist workflow snapshots and audit events.
- Prevent duplicate simulated execution through idempotency controls.

## 3. System Architecture

The project uses a modular Python architecture.

| Module | Responsibility |
|---|---|
| `models.py` | Validated data models and workflow enums |
| `ai_screen.py` | Deterministic claim screening |
| `evidence_flags.py` | Evidence and flag validation |
| `triage.py` | Flag prioritization and summaries |
| `reviewer_queue.py` | Reviewer authorization and review lifecycle |
| `disposition.py` | Human-review disposition evaluation |
| `outcome_gate.py` | Adverse-action authorization gate |
| `storage.py` | Persistent snapshots and audit records |
| `workflow.py` | End-to-end workflow orchestration and recovery |
| `execution.py` | Idempotent simulated execution ledger |

### Workflow

1. A synthetic claim packet is submitted.
2. Screening identifies potential issues.
3. Structured flags are linked to supporting evidence.
4. Flags enter the human-review workflow.
5. An authorized reviewer records a decision and reason.
6. The system evaluates the claim disposition.
7. The adverse-action gate checks the required human decisions.
8. An authorized simulation can record a result without performing an external action.
9. Snapshots and audit events provide a persistent record.

## 4. Safety and Human Supervision

The system applies the following controls:

- AI screening flags are not treated as final decisions.
- Human reviewers must be authenticated and authorized.
- Reviewer tenant and scope checks are enforced.
- Self-review is restricted.
- Review decisions require reasons.
- Duplicate decisions are rejected.
- Missing responses and expired reviews do not become approvals.
- Incomplete human review blocks adverse action.
- Execution requests use idempotency and input fingerprinting.
- The demonstration uses simulation-only execution.

A disposition of `adverse_action_confirmed` indicates that the configured human-review conditions were met. It does not mean a real adverse action was performed.

## 5. Technology Stack

- Python 3.13.9
- Pydantic
- PyYAML
- JSON Schema
- pytest
- Streamlit
- pandas
- ReportLab

## 6. Project Setup

Open a terminal in the project directory:

```cmd
cd /d E:\Tayana_Projects\Human_Supervision\AI_Review_Assessment
```

Activate the virtual environment:

```cmd
.venv\Scripts\activate
```

Install dependencies:

```cmd
python -m pip install -r requirements.txt
```

Install the project in editable mode:

```cmd
python -m pip install -e .
```

## 7. Run the Demonstration

Run the end-to-end synthetic workflow:

```cmd
python scripts\run_demo.py
```

The demonstration covers screening, human review, disposition evaluation, simulated execution, and persistence.

The demonstration is designed to resume its saved workflow without resubmitting completed reviews.

## 8. Command-Line Interface

Display a claim's saved workflow status:

```cmd
python scripts\cli.py status --claim-id CLM-DEMO-1001
```

Display its audit events:

```cmd
python scripts\cli.py audit --claim-id CLM-DEMO-1001
```

Run the demonstration through the CLI:

```cmd
python scripts\cli.py demo
```

## 9. Streamlit Dashboard

Launch the read-only dashboard:

```cmd
streamlit run app.py
```

Open the local address printed by Streamlit, usually:

`http://localhost:8501`

The dashboard displays:

- Claim overview and workflow status.
- Screening flags and their evidence.
- Human-review records.
- Adverse-action safety status.
- Audit events.
- The saved claim snapshot.

The dashboard does not submit reviews or perform external actions.

## 10. Automated Testing

Run all tests:

```cmd
python -m pytest -q
```

Generate saved test evidence:

```cmd
python scripts\generate_evidence.py
```

### Latest recorded test result

| Metric | Result |
|---|---:|
| Passed | 63 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Python version | 3.13.9 |
| Platform | Windows 11 |

The recorded test output is stored in `evidence/tests/pytest_latest.txt`, and the machine-readable summary is stored in `reports/evidence_generation_summary.json`.

## 11. Evidence and Reports

The project maintains evidence in the following locations:

- `evidence/demo/snapshots/` — persisted claim workflow snapshots.
- `evidence/demo/audit/` — JSON Lines audit records.
- `evidence/executions/` — simulated execution ledger records.
- `evidence/tests/` — automated test output.
- `reports/` — machine-readable assessment summaries.

These records support inspection of workflow state, reviewer decisions, and execution safety.

## 12. Security and Limitations

This project is a local educational prototype, not a production insurance platform.

Known limitations include:

- Screening is deterministic and rule-based; it is not a live AI model integration.
- The demonstration uses synthetic claim and reviewer data.
- Local JSON persistence is intended for a single-process demonstration.
- Atomic file replacement does not provide distributed transaction guarantees.
- Multiprocess locking is not implemented.
- The audit log is not tamper-proof or cryptographically signed.
- An uncertain in-progress execution requires manual reconciliation.
- Authentication is represented through application-level reviewer attributes, not a production identity provider.

A production implementation would require stronger identity management, durable transactional storage, concurrency controls, protected audit infrastructure, monitoring, operational recovery procedures, and appropriate legal and compliance review.

## 13. Project Reflection

Building this AI Review Assessment helped me understand why human supervision is essential when AI systems are used in high-stakes workflows. Automated screening can identify inconsistencies quickly, but a flagged issue should not automatically become a final decision. The system therefore separates AI-generated evidence from human judgment and execution authorization.

I implemented a modular claim review pipeline using Python and Pydantic. The screening component identifies missing documents and date inconsistencies, while the evidence layer links each flag to the relevant source fields. The reviewer workflow enforces authentication, authorization, tenant boundaries, reasons for decisions, duplicate prevention, and timeout handling. I also implemented recovery and persistent snapshots so that an interrupted workflow can resume without resetting its original review deadlines.

One important learning outcome was understanding that a missing human response must never be interpreted as approval. The adverse-action gate requires explicit human confirmation, and the execution ledger uses idempotency and input fingerprinting to prevent repeated simulated operations. The demonstration also maintains a strict separation between a confirmed disposition and an actual external action.

I added automated tests for workflow behavior, authorization, adverse-action controls, persistence, recovery, and execution. The latest complete test run passed all 63 tests. A Streamlit dashboard provides read-only visibility into screening flags, reviewer decisions, and audit events. The command-line interface and saved evidence make the system easier to inspect and demonstrate.

Overall, this project improved my understanding of human-in-the-loop architecture, auditability, safe workflow orchestration, failure recovery, and idempotent execution. It also taught me to document prototype limitations clearly rather than presenting an educational implementation as production-ready.

## 14. Conclusion

The assessment demonstrates a human-supervised AI review architecture in which automated screening assists reviewers but does not independently authorize adverse actions. Explicit decisions, controlled execution, recovery, and persistent evidence form the foundation of the implementation.
