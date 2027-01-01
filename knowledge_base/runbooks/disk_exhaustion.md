# Disk Space Exhaustion
Tags: disk, storage, write, logging, postgres

## Symptoms
- Write failures, log rotation errors, or PostgreSQL WAL write errors.
- Service health degrades with `No space left on device`.

## Checks
1. Review application and database logs for filesystem write errors.

## Guidance
- Escalate to operations for safe disk cleanup; never run arbitrary shell commands.
