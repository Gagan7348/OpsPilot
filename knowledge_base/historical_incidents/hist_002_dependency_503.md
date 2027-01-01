# HIST-002: Payment 503 Due to Dependency Timeout (Similar Symptom, Different Cause)
Tags: dependency, network, 503, payment-service, timeout

## Symptoms
HTTP 503 on `/payments` looked identical to pool exhaustion, but `payment_db_pool_checked_out` stayed at 0.

## Resolution
DB pool recycle was NOT recommended; escalated for upstream network review.
