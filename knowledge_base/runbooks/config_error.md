# Application Configuration Error
Tags: config, env, auth, startup, 500, payment-service

## Symptoms
- Immediate failures after deployment or environment variable changes.
- Missing tokens, invalid DB URL, or authentication errors in logs.

## Checks
1. Inspect startup and error logs for missing environment variables or auth failures.
2. Confirm whether DB sessions exist at all.

## Guidance
- Escalate for human review to fix configuration safely.
