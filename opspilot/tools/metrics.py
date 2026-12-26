"""Read-only Prometheus metrics tool with fixed named queries."""

import os
import httpx

from opspilot.tools.base import ToolResult

ALLOWED_METRIC_QUERIES: dict[str, str] = {
    "payment_requests_total": "payment_requests_total",
    "payment_5xx_total": 'payment_requests_total{status_code=~"5.."}',
    "payment_db_pool_size": "payment_db_pool_size",
    "payment_db_pool_checked_out": "payment_db_pool_checked_out",
    "payment_db_pool_overflow": "payment_db_pool_overflow",
}


def query_prometheus_metrics(
    query_name: str,
    prometheus_url: str | None = None,
    timeout_seconds: float = 5.0,
) -> ToolResult:
    """Execute an allowlisted named query against Prometheus."""
    base_url = (prometheus_url or os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")).rstrip("/")
    if query_name not in ALLOWED_METRIC_QUERIES:
        return ToolResult(
            tool_name="query_prometheus_metrics",
            status="error",
            source=base_url,
            error=f"Query '{query_name}' is not in ALLOWED_METRIC_QUERIES",
        )

    promql = ALLOWED_METRIC_QUERIES[query_name]
    try:
        resp = httpx.get(
            f"{base_url}/api/v1/query",
            params={"query": promql},
            timeout=timeout_seconds,
        )
        resp.raise_for_status()
        payload = resp.json()
        results = payload.get("data", {}).get("result", [])
        if not results:
            return ToolResult(
                tool_name="query_prometheus_metrics",
                status="error",
                source=base_url,
                data={"query_name": query_name, "results": []},
                error="Prometheus returned empty result",
            )
        return ToolResult(
            tool_name="query_prometheus_metrics",
            status="ok",
            source=base_url,
            data={"query_name": query_name, "results": results[:20]},
        )
    except httpx.TimeoutException as exc:
        return ToolResult(
            tool_name="query_prometheus_metrics",
            status="timeout",
            source=base_url,
            error=f"Prometheus query timed out: {exc}",
        )
    except Exception as exc:
        return ToolResult(
            tool_name="query_prometheus_metrics",
            status="error",
            source=base_url,
            error=str(exc),
        )
