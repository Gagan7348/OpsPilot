"""Tests for /health endpoint, startup without GROQ_API_KEY, and log redaction."""

import logging
from fastapi.testclient import TestClient

from opspilot.core.logging import SecretRedactingFilter
from opspilot.db.session import get_db, init_db
from opspilot.llm.groq_client import get_groq_client
from opspilot.main import app


def test_health_ok():
    init_db()
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_health_returns_503_when_db_fails():
    def broken_db():
        class BrokenSession:
            def execute(self, *_args, **_kwargs):
                raise RuntimeError("Simulated DB failure")

        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    try:
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["database"] == "disconnected"
    finally:
        app.dependency_overrides.clear()


def test_app_starts_without_groq_api_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    from opspilot.core.config import get_settings

    get_settings.cache_clear()
    try:
        assert get_groq_client() is None
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
    finally:
        get_settings.cache_clear()


def test_groq_api_key_never_appears_in_logs(monkeypatch):
    secret = "gsk_test_secret_12345"
    monkeypatch.setenv("GROQ_API_KEY", secret)
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"Attempted call with key {secret}",
        args=(),
        exc_info=None,
    )
    redactor = SecretRedactingFilter()
    assert redactor.filter(record) is True
    assert secret not in record.getMessage()
    assert "[REDACTED]" in record.getMessage()
