"""Pytest fixtures for integration test environment isolation."""

import os
import httpx
import pytest


@pytest.fixture(autouse=True)
def reset_fault_around_integration(request):
    """Reset the test environment before and after any @pytest.mark.integration test."""
    if request.node.get_closest_marker("integration") is None:
        yield
        return

    payment_url = os.getenv("PAYMENT_URL", "http://127.0.0.1:8001")
    token = os.getenv("FAULT_ADMIN_TOKEN", "dev-fault-token")
    headers = {"X-Fault-Admin-Token": token}

    try:
        httpx.post(f"{payment_url}/_internal/faults/reset", headers=headers, timeout=5.0)
    except Exception:
        pass
    try:
        yield
    finally:
        try:
            httpx.post(f"{payment_url}/_internal/faults/reset", headers=headers, timeout=5.0)
        except Exception:
            pass
