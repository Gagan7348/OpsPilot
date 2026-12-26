"""Prometheus metrics for Payment Service."""

from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

from services.payment_service.db import engine

REQUESTS_TOTAL = Counter(
    "payment_requests_total",
    "Total HTTP requests to Payment Service",
    ["method", "endpoint", "status_code"],
)

REQUEST_DURATION_SECONDS = Histogram(
    "payment_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)

DB_POOL_SIZE = Gauge(
    "payment_db_pool_size",
    "Configured database connection pool size",
)

DB_POOL_CHECKED_OUT = Gauge(
    "payment_db_pool_checked_out",
    "Currently checked-out database connections",
)

DB_POOL_OVERFLOW = Gauge(
    "payment_db_pool_overflow",
    "Current database connection pool overflow (0 or more)",
)


def update_pool_metrics() -> None:
    """Refresh SQLAlchemy pool gauges."""
    pool = engine.pool
    DB_POOL_SIZE.set(pool.size())
    DB_POOL_CHECKED_OUT.set(pool.checkedout())
    DB_POOL_OVERFLOW.set(max(0, pool.overflow()))


def render_metrics() -> tuple[bytes, str]:
    """Update pool gauges and return Prometheus exposition payload."""
    update_pool_metrics()
    return generate_latest(), CONTENT_TYPE_LATEST
