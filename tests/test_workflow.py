"""Unit and integration tests for Phase 4 end-to-end incident workflow."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import time
from types import SimpleNamespace
from fastapi.testclient import TestClient
import pytest

from opspilot.core.config import get_settings
from opspilot.db.session import init_db
from opspilot.investigator.service import investigate_incident
from opspilot.main import app


def _make_fake_groq(payload: dict | str | Exception):
    class FakeCompletions:
        def create(self, **_kwargs):
            if isinstance(payload, Exception):
                raise payload
            content = payload if isinstance(payload, str) else json.dumps(payload)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
            )

    return SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))


def test_investigator_handles_groq_error_invalid_json_and_hallucinated_ids(monkeypatch):
    from opspilot.investigator import service as inv_svc
    from opspilot.tools.base import ToolResult

    fake_bundle = {
        "check_service_health": {"evidence_id": "ev-h1", "status": "error", "data": {}, "error": "503"},
        "analyze_log_errors": {"evidence_id": "ev-l1", "status": "ok", "data": {"total_errors": 2}, "error": None},
    }
    monkeypatch.setattr(
        inv_svc,
        "_collect_evidence",
        lambda: (fake_bundle, {"ev-h1", "ev-l1"}, []),
    )

    # 1. Groq exception/timeout
    res_err = investigate_incident("t", "d", llm_client=_make_fake_groq(TimeoutError("timeout")))
    assert res_err["status"] == "REQUIRES_HUMAN_REVIEW"

    # 2. Invalid JSON
    res_bad_json = investigate_incident("t", "d", llm_client=_make_fake_groq("not json"))
    assert res_bad_json["status"] == "REQUIRES_HUMAN_REVIEW"

    # 3. Hallucinated evidence ID
    res_hallucinated = investigate_incident(
        "t",
        "d",
        llm_client=_make_fake_groq(
            {
                "root_cause": "pool",
                "confidence": "HIGH",
                "cited_evidence_ids": ["ev-does-not-exist"],
                "recommended_action": "recycle_payment_pool",
                "insufficient_evidence": False,
                "summary": "bad",
            }
        ),
    )
    assert res_hallucinated["status"] == "INSUFFICIENT_EVIDENCE"


def test_workflow_rejection_no_approval_and_concurrent_execute(monkeypatch):
    monkeypatch.setenv("APPROVER_TOKENS", "tok-1:alice")
    monkeypatch.setenv("REMEDIATION_ADMIN_TOKEN", "rem-tok")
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
            "cited_evidence_ids": ["ev-1"],
            "recommended_action": "recycle_payment_pool",
            "summary": "Recycle pool",
            "pre_sessions": [],
        },
    )

    with TestClient(app) as client:
        # 1. Rejection path
        c1 = client.post("/incidents", json={"title": "Pool issue", "description": "503s"}).json()
        k1 = c1["incident_key"]
        client.post(f"/incidents/{k1}/investigate")
        rej = client.post(
            f"/incidents/{k1}/approve",
            headers={"X-Approver-Token": "tok-1"},
            json={"action_name": "recycle_payment_pool", "decision": "REJECTED"},
        )
        assert rej.status_code == 200
        assert rej.json()["approver_id"] == "alice"
        assert client.post(f"/incidents/{k1}/execute", headers={"X-Approver-Token": "tok-1"}).status_code == 409

        # 2. No approval -> execute fails
        c2 = client.post("/incidents", json={"title": "Pool issue 2", "description": "503s"}).json()
        k2 = c2["incident_key"]
        client.post(f"/incidents/{k2}/investigate")
        assert client.post(f"/incidents/{k2}/execute", headers={"X-Approver-Token": "tok-1"}).status_code == 409

        # 3. Concurrent execute -> only 1 succeeds
        client.post(
            f"/incidents/{k2}/approve",
            headers={"X-Approver-Token": "tok-1"},
            json={"action_name": "recycle_payment_pool", "decision": "APPROVED"},
        )

        class FakeResp:
            status_code = 200
            def raise_for_status(self): pass
            def json(self): return {"status": "recycled"}

        monkeypatch.setattr(inc_api.httpx, "post", lambda *_a, **_kw: FakeResp())

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(client.post, f"/incidents/{k2}/execute", headers={"X-Approver-Token": "tok-1"})
            f2 = pool.submit(client.post, f"/incidents/{k2}/execute", headers={"X-Approver-Token": "tok-1"})
            codes = sorted([f1.result().status_code, f2.result().status_code])
        assert codes == [200, 409]
    get_settings.cache_clear()


def test_legitimate_new_connection_not_force_closed():
    from services.payment_service.db import _checked_out_conns, _conn_lock, recycle_stuck_connections

    class DummyConn:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True

    fresh = DummyConn()
    with _conn_lock:
        _checked_out_conns[id(fresh)] = {
            "conn": fresh,
            "pid": 999,
            "checked_out_at": time.monotonic(),
        }
    try:
        closed = recycle_stuck_connections(max_age_seconds=5.0)
        assert closed == 0
        assert fresh.closed is False
    finally:
        with _conn_lock:
            _checked_out_conns.pop(id(fresh), None)


def test_full_path_to_resolved_and_failed_verification_and_timeout(monkeypatch):
    import httpx
    from opspilot.api import incidents as inc_api
    from opspilot.tools.base import ToolResult

    monkeypatch.setenv("APPROVER_TOKENS", "tok-1:alice")
    monkeypatch.setenv("REMEDIATION_ADMIN_TOKEN", "rem-tok")
    get_settings.cache_clear()
    init_db()

    monkeypatch.setattr(
        inc_api,
        "investigate_incident",
        lambda _t, _d: {
            "status": "AWAITING_APPROVAL",
            "root_cause": "Pool exhausted",
            "confidence": "HIGH",
            "cited_evidence_ids": ["ev-1"],
            "recommended_action": "recycle_payment_pool",
            "summary": "Recycle pool",
            "pre_sessions": [{"pid": 101, "backend_start": "t0", "state": "idle"}],
        },
    )

    class FakeResp:
        def __init__(self, status_code=200, payload=None):
            self.status_code = status_code
            self._payload = payload or {"status": "recycled"}
        def raise_for_status(self): pass
        def json(self): return self._payload

    with TestClient(app) as client:
        # 1. Full path to RESOLVED
        k1 = client.post("/incidents", json={"title": "Pool", "description": "503"}).json()["incident_key"]
        client.post(f"/incidents/{k1}/investigate")
        client.post(
            f"/incidents/{k1}/approve",
            headers={"X-Approver-Token": "tok-1"},
            json={"action_name": "recycle_payment_pool", "decision": "APPROVED"},
        )
        monkeypatch.setattr(inc_api.httpx, "post", lambda url, **_kw: FakeResp(201 if "/payments" in url else 200))
        assert client.post(f"/incidents/{k1}/execute", headers={"X-Approver-Token": "tok-1"}).status_code == 200

        monkeypatch.setattr(inc_api, "check_service_health", lambda _s: ToolResult(tool_name="h", status="ok", source="s"))
        monkeypatch.setattr(inc_api, "query_prometheus_metrics", lambda _q: ToolResult(tool_name="m", status="ok", source="s", data={"results": [{"value": [0, "0"]}]}))
        monkeypatch.setattr(inc_api, "check_db_diagnostics", lambda: ToolResult(tool_name="d", status="ok", source="s", data={"sessions": []}))
        v1 = client.post(f"/incidents/{k1}/verify", headers={"X-Approver-Token": "tok-1"})
        assert v1.status_code == 200
        assert v1.json()["status"] == "RESOLVED"
        assert v1.json()["resolved"] is True

        # 2. Failed verification when fault recurs
        k2 = client.post("/incidents", json={"title": "Pool 2", "description": "503"}).json()["incident_key"]
        client.post(f"/incidents/{k2}/investigate")
        client.post(
            f"/incidents/{k2}/approve",
            headers={"X-Approver-Token": "tok-1"},
            json={"action_name": "recycle_payment_pool", "decision": "APPROVED"},
        )
        assert client.post(f"/incidents/{k2}/execute", headers={"X-Approver-Token": "tok-1"}).status_code == 200
        monkeypatch.setattr(inc_api, "check_service_health", lambda _s: ToolResult(tool_name="h", status="error", source="s", error="503"))
        v2 = client.post(f"/incidents/{k2}/verify", headers={"X-Approver-Token": "tok-1"})
        assert v2.status_code == 200
        assert v2.json()["status"] == "FAILED"
        assert v2.json()["resolved"] is False

        # 3. Remediation timeout -> 504 + FAILED
        k3 = client.post("/incidents", json={"title": "Pool 3", "description": "503"}).json()["incident_key"]
        client.post(f"/incidents/{k3}/investigate")
        client.post(
            f"/incidents/{k3}/approve",
            headers={"X-Approver-Token": "tok-1"},
            json={"action_name": "recycle_payment_pool", "decision": "APPROVED"},
        )
        def _timeout(*_a, **_kw):
            raise httpx.TimeoutException("timed out")
        monkeypatch.setattr(inc_api.httpx, "post", _timeout)
        ex3 = client.post(f"/incidents/{k3}/execute", headers={"X-Approver-Token": "tok-1"})
        assert ex3.status_code == 504
        assert client.get(f"/incidents/{k3}").json()["status"] == "FAILED"
    get_settings.cache_clear()


def test_execute_and_verify_require_auth_and_empty_approver_tokens_refused(monkeypatch):
    monkeypatch.setenv("APPROVER_TOKENS", "")
    get_settings.cache_clear()
    init_db()
    with TestClient(app) as client:
        k = client.post("/incidents", json={"title": "Auth test", "description": "503"}).json()["incident_key"]
        assert client.post(f"/incidents/{k}/approve", json={"action_name": "recycle_payment_pool", "decision": "APPROVED"}).status_code == 403
        assert client.post(f"/incidents/{k}/execute").status_code == 403
        assert client.post(f"/incidents/{k}/verify").status_code == 403
    get_settings.cache_clear()


def test_orphaned_connection_closed_by_recycle():
    from services.payment_service.db import _all_conns, _checked_out_conns, _conn_lock, recycle_stuck_connections

    class DummyConn:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True

    orphaned = DummyConn()
    with _conn_lock:
        _all_conns[id(orphaned)] = orphaned
        _checked_out_conns.pop(id(orphaned), None)
    try:
        closed = recycle_stuck_connections(max_age_seconds=5.0)
        assert closed >= 1
        assert orphaned.closed is True
    finally:
        with _conn_lock:
            _all_conns.pop(id(orphaned), None)


@pytest.mark.integration
def test_incidents_survive_backend_recreate():
    import subprocess
    import httpx

    backend_url = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
    created = httpx.post(
        f"{backend_url}/incidents",
        json={"title": "Persistence check", "description": "Survives recreate"},
        timeout=5.0,
    )
    assert created.status_code == 201
    key = created.json()["incident_key"]

    subprocess.run(
        ["docker", "compose", "up", "-d", "--force-recreate", "--wait", "backend"],
        check=True,
        capture_output=True,
        text=True,
    )

    fetched = httpx.get(f"{backend_url}/incidents/{key}", timeout=5.0)
    assert fetched.status_code == 200
    assert fetched.json()["incident_key"] == key
    assert len(fetched.json()["audit_events"]) >= 1
