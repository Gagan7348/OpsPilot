"""Unit tests for Phase 7 incident management, audit trail, and report export."""

from uuid import uuid4
from fastapi.testclient import TestClient

from opspilot.core.config import get_settings
from opspilot.db.session import init_db
from opspilot.main import app


def test_list_search_filter_and_invalid_status(monkeypatch):
    monkeypatch.setenv("APPROVER_TOKENS", "tok-p7:operator-p7")
    get_settings.cache_clear()
    init_db()

    tag = uuid4().hex[:6]
    with TestClient(app) as client:
        r1 = client.post(
            "/incidents",
            json={"title": f"Pool timeout {tag}", "description": "DB pool full", "severity": "HIGH"},
        )
        r2 = client.post(
            "/incidents",
            json={"title": f"Minor warning {tag}", "description": "Low disk notice", "severity": "LOW"},
        )
        assert r1.status_code == 201 and r2.status_code == 201
        k1 = r1.json()["incident_key"]

        # Search by unique tag
        listed = client.get("/incidents", params={"q": tag})
        assert listed.status_code == 200
        body = listed.json()
        assert body["total"] == 2
        assert len(body["incidents"]) == 2

        # Filter by severity
        high_only = client.get("/incidents", params={"q": tag, "severity": "HIGH"})
        assert high_only.status_code == 200
        assert high_only.json()["total"] == 1
        assert high_only.json()["incidents"][0]["incident_key"] == k1

        # Filter by valid status
        new_only = client.get("/incidents", params={"q": tag, "status": "NEW"})
        assert new_only.status_code == 200
        assert new_only.json()["total"] == 2

        # Invalid status returns 400
        bad = client.get("/incidents", params={"status": "BOGUS_STATE"})
        assert bad.status_code == 400


def test_timeline_audit_and_report_exports(monkeypatch):
    monkeypatch.setenv("APPROVER_TOKENS", "tok-p7:operator-p7")
    get_settings.cache_clear()
    init_db()

    from opspilot.api import incidents as inc_api

    monkeypatch.setattr(
        inc_api,
        "investigate_incident",
        lambda _t, _d: {
            "status": "AWAITING_APPROVAL",
            "root_cause": "Pool exhausted",
            "confidence": "HIGH",
            "cited_evidence_ids": ["ev-db-1"],
            "recommended_action": "recycle_payment_pool",
            "summary": "Connection pool exhausted under load.",
            "pre_sessions": [],
        },
    )

    with TestClient(app) as client:
        created = client.post(
            "/incidents",
            json={"title": "Report test incident", "description": "Testing Phase 7 report", "severity": "HIGH"},
        ).json()
        key = created["incident_key"]

        assert client.post(f"/incidents/{key}/investigate").status_code == 200
        assert (
            client.post(
                f"/incidents/{key}/approve",
                headers={"X-Approver-Token": "tok-p7"},
                json={"action_name": "recycle_payment_pool", "decision": "APPROVED"},
            ).status_code
            == 200
        )

        # Enriched detail & timeline
        detail = client.get(f"/incidents/{key}")
        assert detail.status_code == 200
        d = detail.json()
        assert d["severity"] == "HIGH"
        assert len(d["investigations"]) == 1
        assert len(d["approvals"]) == 1
        assert len(d["timeline"]) >= 4
        timestamps = [item["created_at"] for item in d["timeline"]]
        assert timestamps == sorted(timestamps)

        # Per-incident audit endpoint + filter
        inc_audit = client.get(f"/incidents/{key}/audit", params={"event_type": "APPROVAL_APPROVED"})
        assert inc_audit.status_code == 200
        assert inc_audit.json()["count"] == 1
        assert inc_audit.json()["events"][0]["actor"] == "operator-p7"

        # Global audit endpoint
        global_audit = client.get("/audit", params={"incident_key": key})
        assert global_audit.status_code == 200
        assert global_audit.json()["total"] >= 3

        # Report JSON
        rep_json = client.get(f"/incidents/{key}/report", params={"format": "json"})
        assert rep_json.status_code == 200
        rj = rep_json.json()
        assert rj["incident_key"] == key
        assert rj["latest_investigation"]["root_cause"] == "Pool exhausted"
        assert rj["latest_approval"]["approver_id"] == "operator-p7"

        # Report Markdown
        rep_md = client.get(f"/incidents/{key}/report", params={"format": "markdown"})
        assert rep_md.status_code == 200
        assert "text/markdown" in rep_md.headers["content-type"]
        assert f"# Incident Report: {key}" in rep_md.text
        assert "Pool exhausted" in rep_md.text
