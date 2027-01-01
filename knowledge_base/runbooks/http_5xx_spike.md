# Increased HTTP 5xx Errors
Tags: http, 5xx, 503, 500, errors, payment-service

## Symptoms
- Rising `payment_5xx_total` metric.
- Clients observe failed payment requests.

## Checks
1. Group `ERROR` logs to identify exception type (pool timeout vs. dependency error vs. config error).
2. Verify `/health` on `payment-service` and DB connectivity.

## Guidance
- Match remediation strictly to the observed root cause in logs and DB diagnostics.
