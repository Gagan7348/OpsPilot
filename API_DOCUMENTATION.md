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
