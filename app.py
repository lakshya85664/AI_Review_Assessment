
"""Read-only Streamlit dashboard for the synthetic AI review system."""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT / "evidence" / "demo" / "snapshots"
AUDIT_DIR = ROOT / "evidence" / "demo" / "audit"

st.set_page_config(
    page_title="AI Review Assessment",
    page_icon="🔎",
    layout="wide",
)

st.title("AI Insurance Claim Review Dashboard")
st.caption(
    "Tayana Activities | Human-supervised AI review | "
    "Synthetic demonstration data only"
)

st.warning(
    "Read-only assessment dashboard. "
    "No real insurance decisions or external actions are performed."
)


@st.cache_data
def load_claims():
    claims = []

    if not SNAPSHOTS_DIR.exists():
        return claims

    for path in sorted(SNAPSHOTS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            state = data["state"]
            claims.append(state)
        except (OSError, json.JSONDecodeError, KeyError):
            continue

    return claims


def load_audit(claim_id):
    path = AUDIT_DIR / f"{claim_id}.jsonl"

    if not path.exists():
        return []

    events = []

    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
    except (OSError, json.JSONDecodeError):
        return []

    return events


claims = load_claims()

if not claims:
    st.error("No claim snapshots found.")
    st.info(
        "Run `python scripts\\run_demo.py` from the project root "
        "to generate synthetic demonstration evidence."
    )
    st.stop()

claim_ids = [claim["claim_id"] for claim in claims]
selected_claim_id = st.sidebar.selectbox(
    "Select claim",
    options=claim_ids,
)

claim = next(
    item for item in claims
    if item["claim_id"] == selected_claim_id
)

flags = claim.get("flags", [])
reviews = claim.get("reviews", [])
audit_events = load_audit(selected_claim_id)

st.sidebar.divider()
st.sidebar.caption("Assessment controls")
st.sidebar.write("Dashboard mode: Read only")
st.sidebar.write("External actions: Disabled")

st.header("Claim overview")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Screening flags", len(flags))
col2.metric("Human reviews", len(reviews))
col3.metric("Audit events", len(audit_events))
col4.metric(
    "Workflow status",
    claim.get("workflow_status", "unknown").replace("_", " ").title(),
)

st.write(f"**Claim ID:** {claim.get('claim_id')}")
st.write(f"**Tenant:** {claim.get('tenant_id')}")
st.write(f"**Claim type:** {claim.get('packet', {}).get('claim_type')}")
st.write(f"**Disposition:** `{claim.get('disposition')}`")
st.write(f"**Explanation:** {claim.get('explanation')}")

st.divider()
st.header("AI screening flags")

if flags:
    flag_rows = [
        {
            "Flag ID": flag.get("flag_id"),
            "Category": flag.get("category"),
            "Severity": flag.get("severity"),
            "Status": flag.get("status"),
            "Description": flag.get("description"),
        }
        for flag in flags
    ]
    st.dataframe(
        pd.DataFrame(flag_rows),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.success("No screening flags found.")

with st.expander("View evidence linked to screening flags"):
    for flag in flags:
        st.subheader(flag.get("flag_id"))
        st.write(flag.get("description"))

        for evidence in flag.get("evidence", []):
            st.write(
                f"- **{evidence.get('source_field')}**: "
                f"{evidence.get('observed_value')}"
            )
            st.caption(evidence.get("explanation", ""))

st.divider()
st.header("Human review records")

if reviews:
    review_rows = [
        {
            "Flag ID": review.get("flag_id"),
            "Reviewer": review.get("reviewer_id"),
            "Decision": review.get("decision"),
            "Status": review.get("status"),
            "Reason": review.get("reason"),
            "Reviewed at": review.get("reviewed_at"),
        }
        for review in reviews
    ]

    st.dataframe(
        pd.DataFrame(review_rows),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No human reviews recorded.")

st.divider()
st.header("Adverse-action safety gate")

if claim.get("adverse_action_executed") is False:
    st.success("No adverse action was executed.")
else:
    st.warning(
        "Execution status requires inspection. "
        "This dashboard does not perform any action."
    )

st.write(f"**Disposition:** {claim.get('disposition')}")
st.write(
    "**Execution recorded in workflow snapshot:** "
    f"{claim.get('adverse_action_executed')}"
)

st.divider()
st.header("Audit trail")

if audit_events:
    audit_rows = [
        {
            "Timestamp": event.get("timestamp"),
            "Event": event.get("event_type"),
            "Claim ID": event.get("claim_id"),
            "Details": json.dumps(event.get("details", {})),
        }
        for event in audit_events
    ]

    st.dataframe(
        pd.DataFrame(audit_rows),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No audit events found.")

with st.expander("View complete saved claim snapshot"):
    st.json(claim)

st.caption(
    "Educational synthetic-data demonstration. "
    "Not intended for real insurance claim processing."
)
