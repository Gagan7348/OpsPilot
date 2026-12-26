"""Integration tests for Phase 2 Payment Service, PostgreSQL, and Prometheus."""

import os
import subprocess
import httpx
import pytest

PAYMENT_URL = os.getenv("PAYMENT_URL", "http://127.0.0.1:8001")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")
FAULT_ADMIN_TOKEN = os.getenv("FAULT_ADMIN_TOKEN", "dev-fault-token")


@pytest.mark.integration
def test_payment_crud_and_prometheus_healthy():
    health = httpx.get(f"{PAYMENT_URL}/health", timeout=5.0)
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    create = httpx.post(
        f"{PAYMENT_URL}/payments",
        json={"order_id": "ORD-INT-1", "amount": 42.50, "currency": "USD"},
        timeout=5.0,
    )
    assert create.status_code == 201
    payment_id = create.json()["id"]

    fetched = httpx.get(f"{PAYMENT_URL}/payments/{payment_id}", timeout=5.0)
    assert fetched.status_code == 200
    assert fetched.json()["order_id"] == "ORD-INT-1"

    prom = httpx.get(f"{PROMETHEUS_URL}/-/healthy", timeout=5.0)
    assert prom.status_code == 200


@pytest.mark.integration
def test_fault_auth_required():
    resp = httpx.post(f"{PAYMENT_URL}/_internal/faults/trigger", timeout=5.0)
    assert resp.status_code == 401

    resp_bad = httpx.post(
        f"{PAYMENT_URL}/_internal/faults/trigger",
        headers={"X-Fault-Admin-Token": "wrong-token"},
        timeout=5.0,
    )
    assert resp_bad.status_code == 401


def test_fault_refused_when_token_empty(monkeypatch):
    from fastapi import HTTPException
    from services.payment_service import config, faults

    monkeypatch.setenv("FAULT_ADMIN_TOKEN", "")
    config.get_payment_settings.cache_clear()
    try:
        with pytest.raises(HTTPException) as exc_info:
            faults._verify_fault_admin("any-token")
        assert exc_info.value.status_code == 403
    finally:
        config.get_payment_settings.cache_clear()


@pytest.mark.integration
def test_trigger_failure_reset_recovery_three_times():
    headers = {"X-Fault-Admin-Token": FAULT_ADMIN_TOKEN}

    for cycle in range(3):
        # 1. Trigger pool exhaustion
        trig = httpx.post(
            f"{PAYMENT_URL}/_internal/faults/trigger", headers=headers, timeout=5.0
        )
        assert trig.status_code == 200
        assert trig.json() == {"status": "applied"}

        # 2. Verify failure (503) on /payments and /health
        failed_pay = httpx.post(
            f"{PAYMENT_URL}/payments",
            json={"order_id": f"ORD-FAIL-{cycle}", "amount": 10.0, "currency": "USD"},
            timeout=10.0,
        )
        assert failed_pay.status_code == 503

        failed_health = httpx.get(f"{PAYMENT_URL}/health", timeout=10.0)
        assert failed_health.status_code == 503

        # 3. Reset
        rst = httpx.post(
            f"{PAYMENT_URL}/_internal/faults/reset", headers=headers, timeout=5.0
        )
        assert rst.status_code == 200
        assert rst.json() == {"status": "reset"}

        # 4. Verify recovery
        ok_health = httpx.get(f"{PAYMENT_URL}/health", timeout=5.0)
        assert ok_health.status_code == 200

        ok_pay = httpx.post(
            f"{PAYMENT_URL}/payments",
            json={"order_id": f"ORD-OK-{cycle}", "amount": 10.0, "currency": "USD"},
            timeout=5.0,
        )
        assert ok_pay.status_code == 201


@pytest.mark.integration
def test_no_fault_keywords_in_logs_or_metrics():
    metrics_resp = httpx.get(f"{PAYMENT_URL}/metrics", timeout=5.0)
    assert metrics_resp.status_code == 200
    metrics_text = metrics_resp.text.lower()
    for forbidden in ("fault", "inject", "/_internal"):
        assert forbidden not in metrics_text

    assert "payment_requests_total" in metrics_text
    assert "payment_db_pool_checked_out" in metrics_text

    logs_proc = subprocess.run(
        ["docker", "compose", "logs", "--no-color", "payment-service"],
        capture_output=True,
        text=True,
        check=True,
    )
    logs_text = logs_proc.stdout.lower()
    assert "timeout" in logs_text or "queuepool" in logs_text
    for forbidden in ("fault", "inject", "/_internal"):
        assert forbidden not in logs_text
