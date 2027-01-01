# HIST-010: Database Unavailable During Maintenance
Tags: database, postgres, unavailable, 503

## Symptoms
`connection refused` on port 5432; payment service returned 503s.

## Resolution
Did not run pool recycle; escalated for human review until database service came back up.
