# OpsPilot Project Plan

OpsPilot is an Agentic AI-powered IT Operations assistant that investigates incidents, identifies root causes using real operational evidence, recommends allowlisted remediations, requires human approval, executes remediation, and verifies outcomes.

## Phases (Aligned with `Roadmap.md` and Amendments)

1. **Phase 1 – Project Foundation & Architecture:** FastAPI, Streamlit, SQLite/SQLAlchemy, structured logging, Groq wrapper, Docker Compose, health checks, tests, and core documentation.
2. **Phase 2 – Real Test Environment:** Payment Service (FastAPI), PostgreSQL, Prometheus, and controlled fault injection (without exposing fault names in logs/metrics/APIs visible to agents).
3. **Phase 3 – Diagnostic Tools:** Deterministic Python tools for logs, Prometheus metrics, PostgreSQL connection/pool stats, and service health.
4. **Phase 4 – First End-to-End Incident Workflow:** Database connection pool exhaustion scenario with basic approver authentication, `REQUIRES_HUMAN_REVIEW` fallback, verification, and audit trail.
5. **Phase 5 – Multi-Agent Architecture (LangGraph + Groq):** Minimal knowledge base built beforehand; merged Knowledge Retrieval + Historical Incident agent; LLM used only where judgment is needed.
6. **Phase 6 – Secure Remediation & Human Approval:** Allowlisted endpoints, parameter/target validation, idempotency, and production-target prevention.
7. **Phase 7 – Incident Management & Audit Trail:** Full lifecycle tracking, timeline, and PDF reports.
8. **Phase 8 – Knowledge Base & RAG:** Runbooks and historical incidents in ChromaDB with Sentence Transformers; isolated ground-truth dataset; verified operator feedback memory added after Phase 8 (disabled during main benchmark).
9. **Phase 9 – Expand Incident Scenarios:** Start with 5 fault scenarios, then expand after they pass.
10. **Phase 10 – Evaluation & Benchmarking:** Compare single LLM call, single agent with tools, and multi-agent system.
11. **Phase 11 – Professional Streamlit Dashboard:** Overview, Incident Management, AI Investigation, Approval Center, Knowledge Base, Audit Trail, Analytics.
12. **Phase 12 – Security, Reliability & Final Validation:** Full security/reliability audit and final documentation.
