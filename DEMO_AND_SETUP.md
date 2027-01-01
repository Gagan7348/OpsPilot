# OpsPilot – Setup, Deployment, and Demo Guide

**Tagline:** Investigate. Understand. Resolve. Verify.

## 1. Local Setup (Python)
```cmd
cd /d "C:\AI Fork Projects\OpsPilot"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env
```
Edit `.env` and fill in your `GROQ_API_KEY` and local dev tokens. Never commit `.env`.

## 2. Docker Environment
Ensure Docker Desktop is running, then:
```cmd
docker compose up --build -d
docker compose ps
```
Services (bound to `127.0.0.1`):
- OpsPilot Backend: `http://127.0.0.1:8000` (`/health`, `/docs`)
- OpsPilot Frontend (Streamlit): `http://127.0.0.1:8501`
- Payment Service: `http://127.0.0.1:8001` (`/health`, `/metrics`)
- Prometheus: `http://127.0.0.1:9090`
- PostgreSQL: `127.0.0.1:5432`

## 3. Running Tests
Unit tests (no Docker required):
```cmd
.venv\Scripts\python.exe -m pytest -m "not integration" -q
```
Full suite including integration tests (requires Docker stack running):
```cmd
.venv\Scripts\python.exe -m pytest -q
```

## 4. Fault Injection & Demo Flow (Test Environment Only)
1. Trigger DB connection pool exhaustion (`SCN-01`):
   ```cmd
   curl -X POST http://127.0.0.1:8001/_internal/faults/trigger -H "X-Fault-Admin-Token: dev-fault-token"
   ```
2. Open the Streamlit Dashboard (`http://127.0.0.1:8501`):
   - Create an incident under **Incident Management**.
   - Run the LangGraph investigation under **AI Investigation**.
   - Review the proposed action, enter your `X-Approver-Token`, and click **Approve → Execute → Verify** in **Approval Center**.
3. Reset fault (if needed manually):
   ```cmd
   curl -X POST http://127.0.0.1:8001/_internal/faults/reset -H "X-Fault-Admin-Token: dev-fault-token"
   ```

## 5. Evaluation Methodology
- Isolated ground-truth dataset lives at `evaluation/ground_truth/scenarios.json` (never imported by agents or knowledge base).
- Use `evaluation.runner.run_comparison(scenario_ids, baseline_runner, opspilot_runner)` to generate real measured JSON reports and upload them in **Analytics & Evaluation**.

## 6. Known Limitations
- Live Docker + real Groq end-to-end verification (`approve -> execute -> verify -> RESOLVED`) is still pending in this local environment until Docker Desktop engine and `.env` are enabled.
- Root cause of orphaned PostgreSQL connections in `payment-service` is noted as unproven in `IMPLEMENTATION_CHECKLIST.md`.
- Knowledge base defaults to deterministic lexical IDF retrieval; ChromaDB + SentenceTransformers indexing is available via `KnowledgeBase.index_chroma()` when optional ML packages are installed.
- Report export currently supports `json` and `markdown` (PDF export not yet added).
