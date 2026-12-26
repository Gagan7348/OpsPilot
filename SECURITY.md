# OpsPilot Security Policy

## Phase 1 Controls
- **No hardcoded secrets:** All secrets (e.g., `GROQ_API_KEY`) are loaded from environment variables or `.env`.
- **Git & Docker isolation:** `.gitignore` and `.dockerignore` exclude `.env`, `.venv`, `*.db`, logs, and caches so secrets are never committed or baked into container images.
- **Log redaction:** `opspilot/core/logging.py` includes `SecretRedactingFilter` to redact `GROQ_API_KEY` if it ever appears in a log message.
- **Controlled remediation (future phases):** Remediation will only use authenticated, allowlisted endpoints with explicit human approval and production-target prevention.
