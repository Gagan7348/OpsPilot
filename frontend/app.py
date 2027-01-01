"""OpsPilot Streamlit Dashboard (Phase 11).

Connects strictly to the live FastAPI backend. Displays real data only
and never fabricates metrics, incidents, or evaluation scores.
"""

import json
import os
from typing import Any
import httpx
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
OPEN_EXCLUDED = {"RESOLVED", "FAILED", "REJECTED"}


def api_get(path: str, params: dict[str, Any] | None = None) -> tuple[bool, Any]:
    try:
        resp = httpx.get(f"{BACKEND_URL}{path}", params=params, timeout=10.0)
        if resp.status_code == 200:
            if "text/markdown" in resp.headers.get("content-type", ""):
                return True, resp.text
            return True, resp.json()
        return False, f"HTTP {resp.status_code}: {resp.text}"
    except Exception as exc:
        return False, str(exc)


def api_post(
    path: str,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[bool, Any]:
    try:
        resp = httpx.post(
            f"{BACKEND_URL}{path}",
            json=payload,
            headers=headers,
            timeout=30.0,
        )
        if resp.status_code in (200, 201):
            return True, resp.json()
        return False, f"HTTP {resp.status_code}: {resp.text}"
    except Exception as exc:
        return False, str(exc)


st.set_page_config(page_title="OpsPilot", page_icon="🛠️", layout="wide")
st.sidebar.title("OpsPilot")
st.sidebar.caption("Investigate. Understand. Resolve. Verify.")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview Dashboard",
        "Incident Management",
        "AI Investigation",
        "Approval Center",
        "Knowledge Base",
        "Audit Trail",
        "Analytics & Evaluation",
    ],
)

st.sidebar.divider()
st.sidebar.caption(f"Backend: `{BACKEND_URL}`")


def render_overview() -> None:
    st.title("Overview Dashboard")
    ok_health, health = api_get("/health")
    if ok_health:
        st.success(f"Backend Healthy — DB: {health.get('database')} | Env: {health.get('environment')}")
    else:
        st.error(f"Backend Unreachable: {health}")
        return

    ok_inc, data = api_get("/incidents", {"limit": 100})
    if not ok_inc:
        st.warning(f"Could not load incidents: {data}")
        return

    incidents = data.get("incidents", [])
    total = data.get("total", len(incidents))
    open_count = sum(1 for i in incidents if i.get("status") not in OPEN_EXCLUDED)
    resolved_count = sum(1 for i in incidents if i.get("status") == "RESOLVED")
    critical_count = sum(1 for i in incidents if i.get("severity") == "CRITICAL")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Incidents", total)
    c2.metric("Open Incidents", open_count)
    c3.metric("Resolved Incidents", resolved_count)
    c4.metric("Critical Incidents", critical_count)

    st.subheader("Incidents by Status")
    if incidents:
        counts: dict[str, int] = {}
        for item in incidents:
            s = item.get("status", "UNKNOWN")
            counts[s] = counts.get(s, 0) + 1
        st.bar_chart(counts)
    else:
        st.info("No incidents recorded yet.")

    st.subheader("Recent Activity")
    if incidents:
        st.dataframe(incidents[:15], use_container_width=True)


def render_incidents() -> None:
    st.title("Incident Management")
    with st.expander("Create New Incident"):
        with st.form("create_incident_form"):
            title = st.text_input("Title", placeholder="Payment API 503 pool timeout")
            description = st.text_area("Description", placeholder="Describe symptoms observed...")
            severity = st.selectbox("Severity", ["LOW", "MEDIUM", "HIGH", "CRITICAL"], index=2)
            submitted = st.form_submit_button("Create Incident")
            if submitted:
                ok, res = api_post(
                    "/incidents",
                    {"title": title, "description": description, "severity": severity},
                )
                if ok:
                    st.success(f"Created `{res['incident_key']}` ({res['status']})")
                else:
                    st.error(res)

    st.subheader("Search & Filter")
    f1, f2, f3 = st.columns(3)
    q = f1.text_input("Search (key / title / description)")
    status_filter = f2.selectbox(
        "Status",
        [
            "",
            "NEW",
            "INVESTIGATING",
            "AWAITING_APPROVAL",
            "REMEDIATING",
            "VERIFYING",
            "RESOLVED",
            "FAILED",
            "REJECTED",
            "REQUIRES_HUMAN_REVIEW",
            "INSUFFICIENT_EVIDENCE",
        ],
    )
    severity_filter = f3.selectbox("Severity", ["", "LOW", "MEDIUM", "HIGH", "CRITICAL"])

    params: dict[str, Any] = {"limit": 50}
    if q.strip():
        params["q"] = q.strip()
    if status_filter:
        params["status"] = status_filter
    if severity_filter:
        params["severity"] = severity_filter

    ok, data = api_get("/incidents", params)
    if not ok:
        st.error(data)
        return

    incidents = data.get("incidents", [])
    st.caption(f"Showing {len(incidents)} of {data.get('total', 0)} incidents")
    if not incidents:
        st.info("No matching incidents found.")
        return

    st.dataframe(incidents, use_container_width=True)

    selected = st.selectbox("Inspect Incident", [i["incident_key"] for i in incidents])
    if selected:
        ok_d, detail = api_get(f"/incidents/{selected}")
        if ok_d:
            st.markdown(f"### {detail['incident_key']} — {detail['title']}")
            st.write(f"**Status:** `{detail['status']}` | **Severity:** `{detail.get('severity')}`")
            st.write(detail.get("description", ""))

            st.markdown("#### Timeline")
            st.dataframe(detail.get("timeline", []), use_container_width=True)

            ok_rep, md_report = api_get(f"/incidents/{selected}/report", {"format": "markdown"})
            if ok_rep:
                st.download_button(
                    "Download Markdown Report",
                    data=md_report,
                    file_name=f"{selected}_report.md",
                    mime="text/markdown",
                )
        else:
            st.error(detail)


def render_investigation() -> None:
    st.title("AI Investigation")
    ok, data = api_get("/incidents", {"limit": 50})
    if not ok:
        st.error(data)
        return

    incidents = data.get("incidents", [])
    new_ones = [i["incident_key"] for i in incidents if i.get("status") == "NEW"]
    if not new_ones:
        st.info("No incidents in NEW state. Create an incident under Incident Management first.")
        return

    selected = st.selectbox("Select Incident to Investigate", new_ones)
    if st.button("Run LangGraph Investigation", type="primary"):
        with st.spinner("Running multi-agent investigation..."):
            ok_inv, res = api_post(f"/incidents/{selected}/investigate")
        if ok_inv:
            st.success(f"Investigation completed — status: `{res.get('status')}`")
            c1, c2, c3 = st.columns(3)
            c1.metric("Confidence", res.get("confidence", "N/A"))
            c2.metric("Recommended Action", res.get("recommended_action", "none"))
            c3.metric("Cited Evidence Count", len(res.get("cited_evidence_ids", [])))
            st.subheader("Probable Root Cause")
            st.write(res.get("root_cause", ""))
            st.subheader("Summary")
            st.write(res.get("summary", ""))
            st.subheader("Cited Evidence IDs")
            st.json(res.get("cited_evidence_ids", []))
            if res.get("alternatives"):
                st.subheader("Alternatives")
                st.write(res["alternatives"])
            if res.get("missing_evidence"):
                st.subheader("Missing Evidence")
                st.write(res["missing_evidence"])
        else:
            st.error(res)


def render_approvals() -> None:
    st.title("Approval Center")
    ok, data = api_get("/incidents", {"status": "AWAITING_APPROVAL", "limit": 50})
    if not ok:
        st.error(data)
        return

    awaiting = data.get("incidents", [])
    token = st.text_input("Approver Token (X-Approver-Token)", type="password")

    if not awaiting:
        st.info("No incidents currently awaiting approval.")
        return

    for inc in awaiting:
        key = inc["incident_key"]
        with st.expander(f"{key} — {inc['title']} ({inc['severity']})", expanded=True):
            ok_d, detail = api_get(f"/incidents/{key}")
            if not ok_d:
                st.error(detail)
                continue
            invs = detail.get("investigations", [])
            latest = invs[-1] if invs else {}
            action_name = latest.get("recommended_action", "none")
            st.write(f"**Root Cause:** {latest.get('root_cause', 'N/A')}")
            st.write(f"**Proposed Action:** `{action_name}` | **Confidence:** `{latest.get('confidence', 'N/A')}`")

            b1, b2, b3, b4 = st.columns(4)
            headers = {"X-Approver-Token": token} if token else {}
            if b1.button("Approve", key=f"app_{key}"):
                ok_r, res = api_post(
                    f"/incidents/{key}/approve",
                    {"action_name": action_name, "decision": "APPROVED"},
                    headers=headers,
                )
                st.success(res) if ok_r else st.error(res)
            if b2.button("Reject", key=f"rej_{key}"):
                ok_r, res = api_post(
                    f"/incidents/{key}/approve",
                    {"action_name": action_name, "decision": "REJECTED"},
                    headers=headers,
                )
                st.success(res) if ok_r else st.error(res)
            if b3.button("Execute", key=f"exec_{key}"):
                ok_r, res = api_post(f"/incidents/{key}/execute", headers=headers)
                st.success(res) if ok_r else st.error(res)
            if b4.button("Verify", key=f"ver_{key}"):
                ok_r, res = api_post(f"/incidents/{key}/verify", headers=headers)
                st.success(res) if ok_r else st.error(res)


def render_knowledge() -> None:
    st.title("Knowledge Base")
    doc_type = st.selectbox("Filter by type", ["", "runbook", "historical_incident"])
    params = {"doc_type": doc_type} if doc_type else None
    ok, data = api_get("/knowledge", params)
    if ok:
        st.caption(f"{data.get('count', 0)} documents indexed")
        st.dataframe(data.get("documents", []), use_container_width=True)
    else:
        st.error(data)

    st.subheader("Search Knowledge Base")
    q = st.text_input("Search query", placeholder="database connection pool exhaustion")
    top_k = st.slider("Top results", min_value=1, max_value=10, value=3)
    if q.strip():
        s_params: dict[str, Any] = {"q": q.strip(), "top_k": top_k}
        if doc_type:
            s_params["doc_type"] = doc_type
        ok_s, res = api_get("/knowledge/search", s_params)
        if ok_s:
            if res.get("weak_match"):
                st.warning("Weak match — treat retrieved passages with caution.")
            for item in res.get("results", []):
                with st.expander(f"{item['title']} (score: {item['score']}) — `{item['source_path']}`"):
                    st.write(item["content"])
        else:
            st.error(res)


def render_audit() -> None:
    st.title("Audit Trail")
    c1, c2, c3 = st.columns(3)
    event_type = c1.text_input("Event Type (optional)")
    actor = c2.text_input("Actor (optional)")
    inc_key = c3.text_input("Incident Key (optional)")

    params: dict[str, Any] = {"limit": 100}
    if event_type.strip():
        params["event_type"] = event_type.strip()
    if actor.strip():
        params["actor"] = actor.strip()
    if inc_key.strip():
        params["incident_key"] = inc_key.strip()

    ok, data = api_get("/audit", params)
    if ok:
        st.caption(f"Showing {len(data.get('events', []))} of {data.get('total', 0)} events")
        st.dataframe(data.get("events", []), use_container_width=True)
    else:
        st.error(data)


def render_analytics() -> None:
    st.title("Analytics & Evaluation")
    ok, data = api_get("/incidents", {"limit": 100})
    if ok:
        incidents = data.get("incidents", [])
        if incidents:
            sev_counts: dict[str, int] = {}
            for item in incidents:
                s = item.get("severity", "UNKNOWN")
                sev_counts[s] = sev_counts.get(s, 0) + 1
            st.subheader("Incidents by Severity")
            st.bar_chart(sev_counts)
        else:
            st.info("No incident data available yet.")
    else:
        st.error(data)

    st.divider()
    st.subheader("Evaluation Benchmark Results")
    st.caption(
        "Upload a measured JSON report produced by `evaluation.runner.run_comparison()`. "
        "No benchmark scores are hardcoded."
    )
    uploaded = st.file_uploader("Upload evaluation report JSON", type=["json"])
    if uploaded is not None:
        try:
            report = json.loads(uploaded.read().decode("utf-8"))
            b_sum = report.get("plain_llm_baseline", {}).get("summary", {})
            o_sum = report.get("opspilot_agent", {}).get("summary", {})
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("#### Plain LLM Baseline")
                st.json(b_sum)
            with c2:
                st.markdown("#### OpsPilot Agent")
                st.json(o_sum)
        except Exception as exc:
            st.error(f"Invalid report JSON: {exc}")


PAGES = {
    "Overview Dashboard": render_overview,
    "Incident Management": render_incidents,
    "AI Investigation": render_investigation,
    "Approval Center": render_approvals,
    "Knowledge Base": render_knowledge,
    "Audit Trail": render_audit,
    "Analytics & Evaluation": render_analytics,
}

PAGES[page]()
