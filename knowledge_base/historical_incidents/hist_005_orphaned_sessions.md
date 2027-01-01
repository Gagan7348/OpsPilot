# HIST-005: PostgreSQL Connection Saturation from Orphaned Sessions
Tags: database, connections, postgres, pool, resolved

## Symptoms
Multiple idle-in-transaction sessions from `opspilot-payment-service` held pool slots.

## Resolution
`recycle_payment_pool` cleared stale sessions after human approval.
