# OpsPilot Implementation Checklist

## Phase 1 – Project Foundation and Architecture
- [x] Inspect existing workspace (`Roadmap.md`, git repo)
- [x] Append 8 amendments to `Roadmap.md`
- [x] Create `.gitignore` and `.dockerignore`
- [x] Create `.env.example`, `requirements.txt`, `requirements-dev.txt` (pinned versions)
- [x] Implement `opspilot/core/config.py` and `opspilot/core/logging.py` (JSON + secret redaction)
- [x] Implement `opspilot/db/session.py` and `opspilot/db/models.py` (`Incident`, `AuditEvent`)
- [x] Implement `opspilot/llm/groq_client.py`
- [x] Implement `opspilot/api/health.py` (`200` healthy, `503` on DB failure) and `opspilot/main.py`
- [x] Implement `frontend/app.py` (Streamlit shell)
- [x] Create `Dockerfile.backend`, `Dockerfile.frontend` (Python 3.12), and `docker-compose.yml`
- [x] Create documentation (`PROJECT_PLAN.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_CHECKLIST.md`, `API_DOCUMENTATION.md`, `SECURITY.md`)
- [x] Create and run `pytest` suite (`tests/test_health.py`, `tests/test_db.py`)
- [x] Verify `docker compose up --build` and container health statuses

## Phase 2 – Build the Real Test Environment
- [x] Add `postgres:16.6-alpine`, `payment-service`, and `prometheus:v2.55.1` to `docker-compose.yml` (ports bound to `127.0.0.1`, slim health checks)
- [x] Implement `services/payment_service/` with configurable small SQLAlchemy pool (`pool_size=2`, `max_overflow=0`, `pool_timeout=2`)
- [x] Return `503` on pool timeout and log real SQLAlchemy error
- [x] Expose Prometheus metrics (`/metrics`) with `max(0, pool.overflow())`
- [x] Implement authenticated, test-only `/_internal/faults/trigger` and `/_internal/faults/reset` (refused if `FAULT_ADMIN_TOKEN` is empty; excluded from access logs and metrics)
- [x] Add `scripts/load_payments.py` load generator
- [x] Add and run `tests/test_payment_service.py` (including 3x trigger/failure/reset/recovery cycle against real PostgreSQL)
