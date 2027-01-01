# HIST-006: Auth Failure After Missing Env Token
Tags: config, env, auth, 500, payment-service

## Symptoms
Admin endpoint returned 403/500 after container restart due to empty token configuration.

## Resolution
Human operator restored environment variable and restarted service.
