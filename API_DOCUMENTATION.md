# OpsPilot API Documentation

## Health Check

### `GET /health`
Checks application and database connectivity (`SELECT 1`).

- **200 OK**
```json
{
  "status": "healthy",
  "service": "OpsPilot",
  "environment": "development",
  "database": "connected"
}
```

- **503 Service Unavailable** (when database check fails)
```json
{
  "status": "unhealthy",
  "service": "OpsPilot",
  "environment": "development",
  "database": "disconnected"
}
```

## Incident Management & Audit Trail

### `GET /incidents`
List, search, and filter incidents.
- Query params: `status`, `severity`, `q` (matches `incident_key`, `title`, or `description`), `limit` (1–100, default `20`), `offset` (default `0`).

### `POST /incidents`
Create a new incident (`title`, `description`, `severity`).

### `GET /incidents/{incident_key}`
Return incident details including `audit_events`, `investigations`, `approvals`, and chronologically sorted `timeline`.

### `POST /incidents/{incident_key}/investigate`
Run the Phase 5 LangGraph investigation workflow.

### `POST /incidents/{incident_key}/approve`
Approve or reject the recommended remediation action (`X-Approver-Token` required).

### `POST /incidents/{incident_key}/execute`
Execute an approved, allowlisted remediation action (enforced via Phase 6 registry; production targets blocked).

### `POST /incidents/{incident_key}/verify`
Verify post-remediation health, metrics, and DB session state.

### `GET /incidents/{incident_key}/audit`
Return audit events for a specific incident. Optional query param: `event_type`.

### `GET /incidents/{incident_key}/report`
Export an incident summary report. Query param: `format` (`json` or `markdown`).

### `GET /audit`
Query the global audit trail. Optional query params: `event_type`, `actor`, `incident_key`, `limit` (1–200, default `50`), `offset` (default `0`).

## Knowledge Base & RAG

### `GET /knowledge`
List operational runbooks and historical incident records. Optional query param: `doc_type` (`runbook` or `historical_incident`).

### `GET /knowledge/search`
Search the knowledge base with provenance metadata and weak-match signaling. Query params: `q`, `top_k` (1–10, default `3`), optional `doc_type`.
