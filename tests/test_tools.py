"""Unit and integration tests for Phase 3 read-only diagnostic tools."""

import json
import os
import subprocess
import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from opspilot.tools.database import check_db_diagnostics
from opspilot.tools.health import check_service_health
from opspilot.tools.incidents import get_recent_incidents
from opspilot.tools.logs import MAX_LINE_LENGTH, analyze_log_errors, collect_logs
from opspilot.tools.metrics import query_prometheus_metrics

PAYMENT_URL = os.getenv("PAYMENT_URL", "http://127.0.0.1:8001")
FAULT_ADMIN_TOKEN = os.getenv("FAULT_ADMIN_TOKEN", "dev-fault-token")


def test_logs_untrusted_masking_truncation_malformed_and_rotation(tmp_path):
    rotated = tmp_path / "app.log.1"
    active = tmp_path / "app.log"

    rotated.write_text(
        json.dumps({"timestamp": "t1", "level": "INFO", "logger": "p", "message": "old_ok"}) + "\n",
        encoding="utf-8",
    )
    long_msg = "A" * (MAX_LINE_LENGTH + 200)
    active.write_text(
        "not-valid-json\n"
        + json.dumps({"timestamp": "t2", "level": "ERROR", "logger": "p", "message": "key gsk_secret_123 failed"}) + "\n"
        + json.dumps({"timestamp": "t3", "level": "INFO", "logger": "p", "message": long_msg}) + "\n",
        encoding="utf-8",
    )

    res = collect_logs(limit=10, since_minutes=None, log_path=str(active))
    assert res.status == "ok"
    assert res.data["skipped_malformed"] == 1
    assert res.data["count"] == 3
    msgs = [e["message"] for e in res.data["logs"]]
    assert "old_ok" in msgs
    assert any("[REDACTED]" in m and "gsk_secret_123" not in m for m in msgs)
    assert any(m.endswith("...[truncated]") for m in msgs)

    err_res = analyze_log_errors(limit=10, since_minutes=None, log_path=str(active))
    assert err_res.status == "ok"
    assert err_res.data["total_errors"] == 1


def test_logs_reads_newest_entries_when_file_exceeds_64kb(tmp_path):
    from datetime import datetime, timezone
    from opspilot.tools.logs import MAX_TOTAL_BYTES

    active = tmp_path / "app.log"
    old_line = json.dumps(
        {"timestamp": "2020-01-01T00:00:00+00:00", "level": "INFO", "logger": "p", "message": "X" * 200}
    )
    # Write > 64 KB of old lines
    num_old = (MAX_TOTAL_BYTES // len(old_line)) + 50
    now_iso = datetime.now(timezone.utc).isoformat()
    newest_line = json.dumps(
        {"timestamp": now_iso, "level": "ERROR", "logger": "p", "message": "newest_pool_timeout"}
    )
    active.write_text("\n".join([old_line] * num_old + [newest_line]) + "\n", encoding="utf-8")

    res = analyze_log_errors(limit=10, since_minutes=5, log_path=str(active))
    assert res.status == "ok"
    assert res.data["total_errors"] == 1
    assert res.data["error_groups"][0]["message"] == "newest_pool_timeout"


def test_metrics_rejects_free_promql_and_handles_unreachable():
    bad = query_prometheus_metrics("up{job='anything'}")
    assert bad.status == "error"
    assert "ALLOWED_METRIC_QUERIES" in (bad.error or "")

    unreachable = query_prometheus_metrics(
        "payment_requests_total", prometheus_url="http://127.0.0.1:59999", timeout_seconds=0.5
    )
    assert unreachable.status in ("error", "timeout")


def test_health_rejects_arbitrary_url_and_handles_unreachable(monkeypatch):
    bad = check_service_health("http://evil.local")
    assert bad.status == "error"
    assert "ALLOWED_SERVICES" in (bad.error or "")

    monkeypatch.setenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:59998")
    unreachable = check_service_health("payment-service", timeout_seconds=0.5)
    assert unreachable.status in ("error", "timeout")
    assert "healthy" not in unreachable.status


def test_get_recent_incidents_returns_structured_result():
    res = get_recent_incidents(limit=5)
    assert res.tool_name == "get_recent_incidents"
    assert res.status == "ok"
    assert res.evidence_id.startswith("ev-")


@pytest.mark.integration
def test_opspilot_ro_cannot_write_and_db_diagnostics_works_during_exhaustion():
    ro_pw = os.getenv("POSTGRES_RO_PASSWORD", "opspilot_ro_pass")
    ro_url = f"postgresql+psycopg2://opspilot_ro:{ro_pw}@127.0.0.1:5432/payments"
    ro_engine = create_engine(ro_url, future=True)
    try:
        with ro_engine.connect() as conn:
            with pytest.raises(ProgrammingError):
                conn.execute(text("CREATE TABLE should_fail (id int)"))
    finally:
        ro_engine.dispose()

    # Healthy state
    healthy_db = check_db_diagnostics()
    assert healthy_db.status == "ok"
    assert healthy_db.data["db_reachable"] is True
    assert healthy_db.data["max_connections"] > 0

    healthy_svc = check_service_health("payment-service")
    assert healthy_svc.status == "ok"

    headers = {"X-Fault-Admin-Token": FAULT_ADMIN_TOKEN}
    try:
        assert httpx.post(f"{PAYMENT_URL}/_internal/faults/trigger", headers=headers, timeout=5.0).status_code == 200

        # Generate traffic during fault so evidence is recorded
        for i in range(2):
            resp = httpx.post(
                f"{PAYMENT_URL}/payments",
                json={"order_id": f"ORD-TOOL-{i}", "amount": 5.0, "currency": "USD"},
                timeout=10.0,
            )
            assert resp.status_code == 503

        # DB diagnostics must still work when payment-service pool is exhausted
        faulty_db = check_db_diagnostics()
        assert faulty_db.status == "ok"
        assert faulty_db.data["total_connections"] >= 2

        # Health check must report error (503), never healthy
        faulty_svc = check_service_health("payment-service", timeout_seconds=10.0)
        assert faulty_svc.status == "error"

        # Metrics must reflect checked-out connections
        metric_res = query_prometheus_metrics("payment_db_pool_checked_out")
        assert metric_res.status == "ok"
        assert len(metric_res.data["results"]) >= 1

        # Backend container can read shared log volume read-only
        proc = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "backend",
                "python",
                "-c",
                "from opspilot.tools.logs import analyze_log_errors; r = analyze_log_errors(); assert r.status == 'ok' and r.data['total_errors'] >= 1, r",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        assert proc.returncode == 0
    finally:
        httpx.post(f"{PAYMENT_URL}/_internal/faults/reset", headers=headers, timeout=5.0)
