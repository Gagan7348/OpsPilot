# High Database Connection Usage
Tags: database, postgres, connections, saturation, pool

## Symptoms
- Active PostgreSQL connection count approaches `max_connections`.
- New services fail to open connections even when individual pools look normal.

## Checks
1. Group `pg_stat_activity` by `application_name`.
2. Identify whether `payment-service` or another client holds excess idle connections.

## Guidance
- Verify connection leaks before requesting pool recycle.
