# Payment API High Latency
Tags: payment-service, latency, slow, performance, timeout

## Symptoms
- P95/P99 latency spikes on `/payments`.
- No immediate 503 errors, or delayed 5xx errors after timeouts.

## Checks
1. Check `payment_db_pool_checked_out` and DB query latency.
2. Check upstream/downstream dependency response times and CPU saturation.

## Guidance
- Do not assume DB pool exhaustion without pool timeout evidence.
