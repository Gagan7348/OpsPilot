# Memory Pressure and OOM Risk
Tags: memory, oom, restart, container, latency

## Symptoms
- Rising RSS memory usage approaching container limits.
- Sudden worker restarts or dropped connections.

## Checks
1. Inspect service uptime and restart logs.
2. Check whether errors occur immediately around process restarts.

## Guidance
- Escalate for human review; recycling DB pool will not resolve memory leaks.
