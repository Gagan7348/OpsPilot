# HIST-003: High Latency from Slow Query
Tags: database, query, latency, slow, postgres

## Symptoms
Payment endpoint P95 latency rose above 4s with intermittent timeouts.

## Resolution
Identified unindexed query in PostgreSQL; escalated for human schema review.
