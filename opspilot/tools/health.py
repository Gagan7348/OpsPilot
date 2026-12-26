"""Read-only service health check tool with fixed service allowlist."""

import os
import httpx

from opspilot.tools.base import ToolResult


def _get_allowed_services() -> dict[str, str]:
    return {
        "payment-service": os.getenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/"),
        "prometheus": os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090").rstrip("/"),
        "opspilot-backend": os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/"),
    }


def check_service_health(
    service_name: str,
    timeout_seconds: float = 5.0,
) -> ToolResult:
    """Check /health (or /-/healthy for Prometheus) for an allowlisted service."""
    services = _get_allowed_services()
    if service_name not in services:
        return ToolResult(
            tool_name="check_service_health",
            status="error",
            source=service_name,
            error=f"Service '{service_name}' is not in ALLOWED_SERVICES",
        )

    base_url = services[service_name]
    health_path = "/-/healthy" if service_name == "prometheus" else "/health"
    target = f"{base_url}{health_path}"

    try:
        resp = httpx.get(target, timeout=timeout_seconds)
        if resp.status_code != 200:
            return ToolResult(
                tool_name="check_service_health",
                status="error",
                source=target,
                data={"http_status": resp.status_code, "body": resp.text[:500]},
                error=f"Service returned HTTP {resp.status_code}",
            )
        return ToolResult(
            tool_name="check_service_health",
            status="ok",
            source=target,
            data={"http_status": 200, "body": resp.text[:500]},
        )
    except httpx.TimeoutException as exc:
        return ToolResult(
            tool_name="check_service_health",
            status="timeout",
            source=target,
            error=f"Health check timed out: {exc}",
        )
    except Exception as exc:
        return ToolResult(
            tool_name="check_service_health",
            status="error",
            source=target,
            error=f"Service unreachable: {exc}",
        )
