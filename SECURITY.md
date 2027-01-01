# OpsPilot Security Policy

## Controls Implemented
- **No hardcoded secrets:** All secrets (`GROQ_API_KEY`, admin tokens, approver tokens) are loaded from environment variables or `.env`.
- **Git & Docker isolation:** `.gitignore` and `.dockerignore` exclude `.env`, `.venv`, `*.db`, logs, and caches so secrets are never committed or baked into container images.
- **Log redaction:** `opspilot/core/logging.py` includes `SecretRedactingFilter` to redact secrets if they appear in log messages.
- **No arbitrary execution:** No Docker socket mounts (`docker.sock`), no `subprocess` shell execution, no `eval`/`exec`, and no unrestricted SQL execution.
- **Allowlisted remediation only:** `opspilot/remediation/registry.py` enforces an explicit action allowlist, strict parameter models (`extra="forbid"`), action version matching, and backend rejection of `production`/`prod` and any environment outside `{"development", "test"}`.
- **Explicit human approval:** Remediation requires authenticated `X-Approver-Token` approval tied to the exact action, with atomic single-use execution claiming.
- **Ground-truth isolation:** `evaluation/ground_truth/scenarios.json` is excluded from `opspilot/agents/` and `knowledge_base/` (enforced by automated tests in `tests/test_security_validation.py` and `tests/test_scenarios.py`).
- **Read-only diagnostics:** Database diagnostic tools use the restricted `opspilot_ro` user and shared logs are mounted read-only.
