# OpsPilot Architecture

## Phase 1 Foundation

```
+-------------------+       HTTP /health       +---------------------+
| Streamlit         | -----------------------> | FastAPI Backend     |
| frontend/app.py   |                          | opspilot/main.py    |
+-------------------+                          +----------+----------+
                                                          |
                                                          v
                                               +---------------------+
                                               | SQLAlchemy / SQLite |
                                               | opspilot.db         |
                                               +---------------------+
```

## Key Design Decisions
- **Environment-driven config:** `opspilot/core/config.py` (`pydantic-settings`) loads `.env` without hardcoding secrets.
- **Structured JSON logging:** `opspilot/core/logging.py` outputs JSON logs and redacts `GROQ_API_KEY` if present.
- **Graceful LLM initialization:** `opspilot/llm/groq_client.py` allows startup without `GROQ_API_KEY` and disables LLM calls until configured.
- **Database abstraction:** SQLite in Phase 1 (`opspilot/db/session.py`), with a clean path to PostgreSQL in Phase 2+.
- **Health checks:** `GET /health` executes `SELECT 1` and returns `200` when healthy or `503` if the database check fails.
