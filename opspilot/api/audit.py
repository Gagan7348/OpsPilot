"""Global audit trail query API (Phase 7)."""

import json
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from opspilot.db.models import AuditEvent, Incident
from opspilot.db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


def _safe_json_loads(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}


@router.get("")
def list_audit_events(
    event_type: str | None = Query(default=None),
    actor: str | None = Query(default=None),
    incident_key: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(AuditEvent, Incident.incident_key).join(
        Incident, AuditEvent.incident_id == Incident.id
    )
    if event_type:
        query = query.filter(AuditEvent.event_type == event_type.strip().upper())
    if actor:
        query = query.filter(AuditEvent.actor == actor.strip())
    if incident_key:
        query = query.filter(Incident.incident_key == incident_key.strip().upper())

    total = query.count()
    rows = (
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "events": [
            {
                "incident_key": inc_key,
                "event_type": event.event_type,
                "actor": event.actor,
                "details": _safe_json_loads(event.details),
                "created_at": event.created_at.isoformat(),
            }
            for event, inc_key in rows
        ],
    }
