# CPU Utilization Spike
Tags: cpu, compute, saturation, latency, container

## Symptoms
- High container CPU usage accompanied by slower API responses.
- Request timeouts without DB connection errors.

## Checks
1. Compare CPU metric spikes against request rate and error logs.
2. Confirm whether DB pool and active queries remain healthy.

## Guidance
- Escalate for human review and workload inspection.
