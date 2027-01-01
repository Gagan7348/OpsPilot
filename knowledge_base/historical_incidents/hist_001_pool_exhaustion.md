# HIST-001: Payment 503 Due to DB Pool Exhaustion
Tags: database, pool, 503, payment-service, resolved

## Symptoms
HTTP 503 on `/payments`, `QueuePool limit` timeouts, `payment_db_pool_checked_out` stuck at 2.

## Resolution
Approved and executed `recycle_payment_pool`; old backend PIDs cleared and test payment succeeded.
