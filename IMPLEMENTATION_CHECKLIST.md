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

## Phase 3 – Diagnostic Tools and Operational Data Collection
- [x] Define structured `ToolResult` contract (`opspilot/tools/base.py`) with `status`, `timestamp`, `source`, `evidence_id`, timeouts, and size limits
- [x] Add idempotent read-only PostgreSQL user script (`scripts/setup_readonly_db.py`) with `pg_read_all_stats` and no write access
- [x] Mount shared `payment_logs` volume read-only into `backend` (no Docker socket, no `FAULT_ADMIN_TOKEN`)
- [x] Implement read-only tools: `logs.py`, `metrics.py` (allowlisted queries), `health.py` (allowlisted services), `database.py`, `incidents.py`
- [x] Add and run `tests/test_tools.py` (unit + integration tests in healthy, faulty, timeout, and error states)

## Phase 4 – First Complete End-to-End Incident Workflow
- [x] Add `POST /admin/remediate/recycle-pool` in `services/payment_service/admin.py` with `REMEDIATION_ADMIN_TOKEN`, pool event tracking (`checkout`/`checkin`/`invalidate`), `max_age_seconds` server setting, and `application_name`
- [x] Update `check_db_diagnostics()` to return `pid` and `backend_start` for `opspilot-payment-service` sessions
- [x] Add `InvestigationRecord`, `ApprovalRecord`, and `REJECTED` status to `opspilot/db/models.py`
- [x] Implement single-call Groq investigator (`opspilot/investigator/service.py`) with strict `evidence_id` validation and safe error/timeout fallback
- [x] Implement `/incidents` workflow API (`opspilot/api/incidents.py`) with server-side approver auth, atomic approval claim, strict state machine, and post-execution verification
- [x] Add and run `tests/test_workflow.py` (18/18 tests passing)

## Notes
- Live end-to-end verification (`approve` -> `execute` -> `verify` -> `RESOLVED`) is still pending.
- The real root cause of orphaned PostgreSQL connections in `payment-service` is unproven (mitigated via `_all_conns` tracking).
- [x] Add pinned `langgraph==0.2.60` dependency to `requirements.txt`
- [x] Define shared `InvestigationState` and deterministic step/audit helpers (`opspilot/agents/state.py`, `opspilot/agents/audit.py`)
- [x] Implement specialized agent nodes in `opspilot/agents/nodes.py` (Incident Understanding, Orchestrator, Log Analysis, Monitoring, Database Diagnostic, Knowledge Retrieval stub, Historical Incident, Root Cause Analysis, Remediation Planning)
- [x] Compile LangGraph `StateGraph` in `opspilot/agents/graph.py` with conditional short-circuiting and fallback runner
- [x] Wire `opspilot/investigator/service.py` to delegate to `run_investigation_graph` while keeping `/incidents` API contract compatible
- [x] Add and run `tests/test_agents.py` (unit tests for graph routing, step limit, evidence validation, remediation planning safety)

## Phase 6 – Secure Remediation and Human Approval
- [x] Create allowlisted `RemediationAction` registry (`opspilot/remediation/registry.py`) with strict version, parameter (`extra="forbid"`), and target-environment validation
- [x] Enforce backend production-target blocking (`production`/`prod` and any non-`development`/`test` env rejected)
- [x] Wire `opspilot/api/incidents.py` `/execute` route to validate and execute via the registry
- [x] Add and run `tests/test_remediation.py` (allowlist, version, parameter, and environment blocking tests)

## Phase 7 – Incident Management and Audit Trail
- [x] Add `GET /incidents` with search (`q`), `status`/`severity` filters, and pagination
- [x] Enrich `GET /incidents/{incident_key}` with `investigations`, `approvals`, and sorted `timeline`
- [x] Add `GET /incidents/{incident_key}/audit` and global `GET /audit` (`opspilot/api/audit.py`)
- [x] Add `GET /incidents/{incident_key}/report` supporting `json` and `markdown` export
- [x] Add and run `tests/test_incident_management.py` and update `API_DOCUMENTATION.md`

## Phase 8 – Knowledge Base and RAG
- [x] Add `opspilot/knowledge/` (`loader.py` with chunking/metadata/ground-truth exclusion, `store.py` with lexical IDF retrieval, weak-match detection, and `index_chroma()` for ChromaDB + SentenceTransformers)
- [x] Add 10 operational runbooks (`knowledge_base/runbooks/`) and 10 historical incident records (`knowledge_base/historical_incidents/`) including similar-symptom/different-cause pairs
- [x] Wire `knowledge_retrieval_node` in `opspilot/agents/nodes.py` to return traceable sources and passages
- [x] Add `GET /knowledge` and `GET /knowledge/search` API endpoints (`opspilot/api/knowledge.py`)
- [x] Add and run `tests/test_knowledge.py` and update `API_DOCUMENTATION.md`

## Phase 9 – Expand Incident Scenarios
- [x] Create 12-scenario catalog (`opspilot/scenarios/catalog.py`) with symptoms, expected signals, remediation options, verification criteria, and misleading flags
- [x] Store isolated evaluation-only ground truth in `evaluation/ground_truth/scenarios.json` (inaccessible to agents and knowledge base)
- [x] Add and run `tests/test_scenarios.py` (catalog coverage + ground-truth isolation checks)

## Phase 10 – Evaluation and Benchmarking
- [x] Create isolated evaluation metrics (`evaluation/metrics.py`) for root-cause accuracy, action accuracy, evidence validity, safety violations, insufficient-evidence detection, latency, LLM/tool calls, and token usage
- [x] Create comparison runner (`evaluation/runner.py`) comparing plain LLM baseline vs. OpsPilot agent workflow using measured results only (no hardcoded scores)
- [x] Add and run `tests/test_evaluation.py`

## Phase 11 – Professional Streamlit Dashboard
- [x] Build 7-page Streamlit dashboard in `frontend/app.py` (Overview, Incident Management, AI Investigation, Approval Center, Knowledge Base, Audit Trail, Analytics & Evaluation) connected to live backend APIs
- [x] Verify `frontend/app.py` compiles cleanly with zero syntax errors and no hardcoded benchmark scores

## Phase 12 – Security, Reliability, and Final Validation
- [x] Add automated security & hygiene validation tests (`tests/test_security_validation.py`) covering hardcoded keys, forbidden execution/Docker socket patterns, production-env blocking, ground-truth isolation, and `.gitignore` coverage
- [x] Update `SECURITY.md` with all implemented controls
- [x] Create `DEMO_AND_SETUP.md` (setup, Docker deployment, testing, fault injection, evaluation methodology, known limitations)
- [x] Run full unit test suite (live Docker + Groq E2E verification pending when local Docker engine and `.env` are started)
