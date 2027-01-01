# Service Dependency Unavailable
Tags: dependency, network, dns, timeout, 503, external

## Symptoms
- HTTP 503/502 errors resembling DB outages.
- Logs show connection refused or DNS errors to an upstream service.

## Checks
1. Check `check_service_health()` and confirm PostgreSQL diagnostics are healthy.
2. Do not confuse upstream outage with DB pool exhaustion.

## Guidance
- Escalate for human review until dependency recovers.
