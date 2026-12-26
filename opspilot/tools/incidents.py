"""Read-only recent incident retrieval tool."""

from opspilot.db.models import Incident
from opspilot.db.session import SessionLocal
from opspilot.tools.base import ToolResult


def get_recent_incidents(limit: int = 10) -> ToolResult:
    """Fetch recent incidents from OpsPilot's metadata database."""
    bounded_limit = max(1, min(limit, 50))
    db = SessionLocal()
    try:
        rows = (
            db.query(Incident)
            .order_by(Incident.created_at.desc())
            .limit(bounded_limit)
            .all()
        )
        items = [
            {
                "incident_key": r.incident_key,
                "title": r.title,
                "severity": r.severity,
                "status": r.status.value,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
        return ToolResult(
            tool_name="get_recent_incidents",
            status="ok",
            source="opspilot:incidents",
            data={"count": len(items), "incidents": items},
        )
    except Exception as exc:
        return ToolResult(
            tool_name="get_recent_incidents",
            status="error",
            source="opspilot:incidents",
            error=str(exc)[:500],
        )
    finally:
        db.close()
