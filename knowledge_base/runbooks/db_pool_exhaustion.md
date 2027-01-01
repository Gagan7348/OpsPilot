# Database Connection Pool Exhaustion
Tags: database, postgres, pool, timeout, 503, payment-service

## Symptoms
- HTTP 503 errors on `/payments` endpoints.
- Log messages showing `QueuePool limit` or `TimeoutError` waiting for a connection.
- `payment_db_pool_checked_out` stays pinned at pool size (`2`).

## Checks
1. Inspect `check_db_diagnostics()` for active `opspilot-payment-service` sessions.
2. Check Prometheus `payment_db_pool_checked_out` and `payment_5xx_total`.
3. Review recent `ERROR` logs for SQLAlchemy pool timeout traces.

## Safe Remediation
- Recommend `recycle_payment_pool` (requires human approval).
- Verify old PostgreSQL backend sessions are gone and a test payment succeeds.
