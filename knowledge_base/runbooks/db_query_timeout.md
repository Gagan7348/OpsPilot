# Database Query Timeout
Tags: database, postgres, query, timeout, latency, slow

## Symptoms
- Elevated request latency and intermittent HTTP 504/500 responses.
- PostgreSQL logs showing `statement timeout` or long-running queries.

## Checks
1. Inspect active queries and duration in `pg_stat_activity`.
2. Distinguish slow queries from pool exhaustion (pool checked-out may not be maxed).

## Guidance
- Recommend human review for query plan/index tuning; do not recycle pool blindly.
