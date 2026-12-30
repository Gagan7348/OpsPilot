"""Incident workflow API: create, investigate, approve/reject, execute, verify, audit."""

import hmac
import json
import logging
from uuid import uuid4
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from opspilot.core.config import get_settings
from opspilot.db.models import (
    ApprovalRecord,
    AuditEvent,
    Incident,
    IncidentStatus,
    InvestigationRecord,
)
from opspilot.db.session import get_db
from opspilot.investigator.service import investigate_incident
from opspilot.remediation.registry import (
    RemediationValidationError,
    execute_remediation_action,
    validate_remediation_request,
)
from opspilot.tools.database import check_db_diagnostics
from opspilot.tools.health import check_service_health
from opspilot.tools.metrics import query_prometheus_metrics

router = APIRouter(prefix="/incidents", tags=["incidents"])
logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.NEW: {IncidentStatus.INVESTIGATING},
    IncidentStatus.INVESTIGATING: {
        IncidentStatus.AWAITING_APPROVAL,
        IncidentStatus.INSUFFICIENT_EVIDENCE,
        IncidentStatus.REQUIRES_HUMAN_REVIEW,
    },
    IncidentStatus.AWAITING_APPROVAL: {
        IncidentStatus.REMEDIATING,
        IncidentStatus.REJECTED,
    },
    IncidentStatus.REMEDIATING: {
        IncidentStatus.VERIFYING,
        IncidentStatus.FAILED,
    },
    IncidentStatus.VERIFYING: {
        IncidentStatus.RESOLVED,
        IncidentStatus.FAILED,
    },
}


def _transition(db: Session, incident: Incident, target: IncidentStatus) -> None:
    allowed = ALLOWED_TRANSITIONS.get(incident.status, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid transition from {incident.status.value} to {target.value}",
        )
    incident.status = target


def _authenticate_approver(x_approver_token: str | None) -> str:
    """Resolve approver identity strictly from server-side APPROVER_TOKENS mapping."""
    settings = get_settings()
    if not settings.approver_tokens:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Approver auth not configured")
    if not x_approver_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing approver token")

    for pair in settings.approver_tokens.split(","):
        if ":" not in pair:
            continue
        tok, identity = pair.split(":", 1)
        if hmac.compare_digest(x_approver_token, tok.strip()):
            return identity.strip()
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid approver token")


def _record_audit(db: Session, incident_id: int, event_type: str, actor: str, details: dict) -> None:
    db.add(
        AuditEvent(
            incident_id=incident_id,
            event_type=event_type,
            actor=actor,
            details=json.dumps(details),
        )
    )


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3)
    severity: str = Field(default="HIGH")


class ApprovalRequest(BaseModel):
    action_name: str
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(body: IncidentCreate, db: Session = Depends(get_db)) -> dict:
    key = f"INC-{uuid4().hex[:8].upper()}"
    incident = Incident(
        incident_key=key,
        title=body.title,
        description=body.description,
        severity=body.severity,
        status=IncidentStatus.NEW,
    )
    db.add(incident)
    db.flush()
    _record_audit(db, incident.id, "INCIDENT_CREATED", "api", {"title": body.title})
    db.commit()
    return {"incident_key": key, "status": incident.status.value}


@router.post("/{incident_key}/investigate")
def investigate(incident_key: str, db: Session = Depends(get_db)) -> dict:
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    _transition(db, incident, IncidentStatus.INVESTIGATING)
    db.commit()

    result = investigate_incident(incident.title, incident.description)
    target_status = IncidentStatus(result["status"])
    _transition(db, incident, target_status)

    inv = InvestigationRecord(
        incident_id=incident.id,
        evidence_ids=json.dumps(result["cited_evidence_ids"]),
        pre_sessions=json.dumps(result["pre_sessions"]),
        root_cause=result["root_cause"],
        confidence=result["confidence"],
        recommended_action=result["recommended_action"],
        status=result["status"],
        summary=result["summary"],
    )
    db.add(inv)
    _record_audit(
        db,
        incident.id,
        "INVESTIGATION_COMPLETED",
        "investigator",
        {"status": result["status"], "recommended_action": result["recommended_action"]},
    )
    db.commit()
    return {"incident_key": incident_key, **result}


@router.post("/{incident_key}/approve")
def approve_or_reject(
    incident_key: str,
    body: ApprovalRequest,
    x_approver_token: str | None = Header(default=None, alias="X-Approver-Token"),
    db: Session = Depends(get_db),
) -> dict:
    approver_id = _authenticate_approver(x_approver_token)
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.status != IncidentStatus.AWAITING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Cannot approve in state {incident.status.value}")

    inv = (
        db.query(InvestigationRecord)
        .filter_by(incident_id=incident.id)
        .order_by(InvestigationRecord.id.desc())
        .first()
    )
    if not inv or inv.recommended_action != body.action_name:
        raise HTTPException(status_code=400, detail="Action does not match investigation recommendation")

    approval = ApprovalRecord(
        incident_id=incident.id,
        action_name=body.action_name,
        approver_id=approver_id,
        decision=body.decision,
        executed=0,
    )
    db.add(approval)
    if body.decision == "REJECTED":
        _transition(db, incident, IncidentStatus.REJECTED)
    _record_audit(
        db,
        incident.id,
        f"APPROVAL_{body.decision}",
        approver_id,
        {"action_name": body.action_name},
    )
    db.commit()
    return {"incident_key": incident_key, "decision": body.decision, "approver_id": approver_id}


@router.post("/{incident_key}/execute")
def execute_remediation(
    incident_key: str,
    x_approver_token: str | None = Header(default=None, alias="X-Approver-Token"),
    db: Session = Depends(get_db),
) -> dict:
    _authenticate_approver(x_approver_token)
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.status != IncidentStatus.AWAITING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Cannot execute in state {incident.status.value}")

    # Atomic single-statement claim
    claimed = db.execute(
        text(
            "UPDATE approvals SET executed = 1 "
            "WHERE id = ("
            "  SELECT id FROM approvals "
            "  WHERE incident_id = :inc_id AND decision = 'APPROVED' AND executed = 0 "
            "  ORDER BY id DESC LIMIT 1"
            ") AND executed = 0"
        ),
        {"inc_id": incident.id},
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="No unused approval available")

    _transition(db, incident, IncidentStatus.REMEDIATING)
    db.commit()

    approval = (
        db.query(ApprovalRecord)
        .filter_by(incident_id=incident.id, decision="APPROVED", executed=1)
        .order_by(ApprovalRecord.id.desc())
        .first()
    )
    action_name = approval.action_name if approval else ""

    try:
        validate_remediation_request(action_name=action_name)
        remediation_data = execute_remediation_action(action_name=action_name)
        _transition(db, incident, IncidentStatus.VERIFYING)
        _record_audit(db, incident.id, "REMEDIATION_EXECUTED", "system", remediation_data)
        db.commit()
        return {"incident_key": incident_key, "status": incident.status.value, "remediation": remediation_data}
    except RemediationValidationError as exc:
        _transition(db, incident, IncidentStatus.FAILED)
        _record_audit(db, incident.id, "REMEDIATION_BLOCKED", "system", {"error": str(exc)})
        db.commit()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        _transition(db, incident, IncidentStatus.FAILED)
        _record_audit(db, incident.id, "REMEDIATION_TIMEOUT", "system", {"error": str(exc)})
        db.commit()
        raise HTTPException(status_code=504, detail="Remediation timed out") from exc
    except Exception as exc:
        _transition(db, incident, IncidentStatus.FAILED)
        _record_audit(db, incident.id, "REMEDIATION_FAILED", "system", {"error": str(exc)})
        db.commit()
        raise HTTPException(status_code=502, detail="Remediation failed") from exc


@router.post("/{incident_key}/verify")
def verify_remediation(
    incident_key: str,
    x_approver_token: str | None = Header(default=None, alias="X-Approver-Token"),
    db: Session = Depends(get_db),
) -> dict:
    _authenticate_approver(x_approver_token)
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.status != IncidentStatus.VERIFYING:
        raise HTTPException(status_code=409, detail=f"Cannot verify in state {incident.status.value}")

    settings = get_settings()
    inv = (
        db.query(InvestigationRecord)
        .filter_by(incident_id=incident.id)
        .order_by(InvestigationRecord.id.desc())
        .first()
    )
    pre_sessions = json.loads(inv.pre_sessions) if inv else []
    pre_keys = {(s["pid"], s["backend_start"]) for s in pre_sessions}

    health_res = check_service_health("payment-service")
    metric_res = query_prometheus_metrics("payment_db_pool_checked_out")
    db_res = check_db_diagnostics()

    test_payment_ok = False
    try:
        pay_resp = httpx.post(
            f"{settings.payment_service_url.rstrip('/')}/payments",
            json={"order_id": f"VERIFY-{incident_key}", "amount": 1.00, "currency": "USD"},
            timeout=5.0,
        )
        test_payment_ok = pay_resp.status_code == 201
    except Exception:
        test_payment_ok = False

    checked_out_zero = False
    if metric_res.status == "ok" and metric_res.data.get("results"):
        val = metric_res.data["results"][0].get("value", [None, None])[1]
        checked_out_zero = float(val) == 0.0 if val is not None else False

    post_sessions = db_res.data.get("sessions", []) if db_res.status == "ok" else []
    post_keys = {(s["pid"], s["backend_start"]) for s in post_sessions}
    old_sessions_gone = len(pre_keys & post_keys) == 0

    all_passed = (
        health_res.status == "ok"
        and test_payment_ok
        and checked_out_zero
        and db_res.status == "ok"
        and old_sessions_gone
    )

    _transition(db, incident, IncidentStatus.RESOLVED if all_passed else IncidentStatus.FAILED)
    _record_audit(
        db,
        incident.id,
        "VERIFICATION_COMPLETED",
        "system",
        {
            "resolved": all_passed,
            "health_ok": health_res.status == "ok",
            "test_payment_ok": test_payment_ok,
            "checked_out_zero": checked_out_zero,
            "old_sessions_gone": old_sessions_gone,
        },
    )
    db.commit()
    return {"incident_key": incident_key, "status": incident.status.value, "resolved": all_passed}


def _safe_json_loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


def _build_timeline(incident: Incident) -> list[dict]:
    items: list[dict] = []
    for e in incident.audit_events:
        items.append(
            {
                "kind": "audit",
                "event_type": e.event_type,
                "actor": e.actor,
                "details": _safe_json_loads(e.details, {}),
                "created_at": e.created_at.isoformat(),
            }
        )
    for inv in incident.investigations:
        items.append(
            {
                "kind": "investigation",
                "event_type": f"INVESTIGATION_{inv.status}",
                "actor": "investigator",
                "details": {
                    "root_cause": inv.root_cause,
                    "confidence": inv.confidence,
                    "recommended_action": inv.recommended_action,
                    "cited_evidence_ids": _safe_json_loads(inv.evidence_ids, []),
                    "summary": inv.summary,
                },
                "created_at": inv.created_at.isoformat(),
            }
        )
    for app in incident.approvals:
        items.append(
            {
                "kind": "approval",
                "event_type": f"APPROVAL_{app.decision}",
                "actor": app.approver_id,
                "details": {
                    "action_name": app.action_name,
                    "decision": app.decision,
                    "executed": bool(app.executed),
                },
                "created_at": app.created_at.isoformat(),
            }
        )
    items.sort(key=lambda x: x["created_at"])
    return items


@router.get("")
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Incident)
    if status_filter:
        try:
            parsed_status = IncidentStatus(status_filter.strip().upper())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status filter: {status_filter}",
            ) from exc
        query = query.filter(Incident.status == parsed_status)
    if severity:
        query = query.filter(Incident.severity == severity.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Incident.incident_key.ilike(pattern),
                Incident.title.ilike(pattern),
                Incident.description.ilike(pattern),
            )
        )

    total = query.count()
    rows = (
        query.order_by(Incident.created_at.desc(), Incident.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "incidents": [
            {
                "incident_key": r.incident_key,
                "title": r.title,
                "description": r.description,
                "severity": r.severity,
                "status": r.status.value,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/{incident_key}")
def get_incident(incident_key: str, db: Session = Depends(get_db)) -> dict:
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {
        "incident_key": incident.incident_key,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity,
        "status": incident.status.value,
        "created_at": incident.created_at.isoformat(),
        "updated_at": incident.updated_at.isoformat(),
        "audit_events": [
            {
                "event_type": e.event_type,
                "actor": e.actor,
                "details": _safe_json_loads(e.details, {}),
                "created_at": e.created_at.isoformat(),
            }
            for e in sorted(incident.audit_events, key=lambda x: (x.created_at, x.id))
        ],
        "investigations": [
            {
                "root_cause": inv.root_cause,
                "confidence": inv.confidence,
                "recommended_action": inv.recommended_action,
                "status": inv.status,
                "cited_evidence_ids": _safe_json_loads(inv.evidence_ids, []),
                "summary": inv.summary,
                "created_at": inv.created_at.isoformat(),
            }
            for inv in sorted(incident.investigations, key=lambda x: (x.created_at, x.id))
        ],
        "approvals": [
            {
                "action_name": app.action_name,
                "approver_id": app.approver_id,
                "decision": app.decision,
                "executed": bool(app.executed),
                "created_at": app.created_at.isoformat(),
            }
            for app in sorted(incident.approvals, key=lambda x: (x.created_at, x.id))
        ],
        "timeline": _build_timeline(incident),
    }


@router.get("/{incident_key}/audit")
def get_incident_audit(
    incident_key: str,
    event_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    events = incident.audit_events
    if event_type:
        wanted = event_type.strip().upper()
        events = [e for e in events if e.event_type.upper() == wanted]
    events = sorted(events, key=lambda x: (x.created_at, x.id))
    return {
        "incident_key": incident.incident_key,
        "count": len(events),
        "events": [
            {
                "event_type": e.event_type,
                "actor": e.actor,
                "details": _safe_json_loads(e.details, {}),
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@router.get("/{incident_key}/report")
def get_incident_report(
    incident_key: str,
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    db: Session = Depends(get_db),
):
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    timeline = _build_timeline(incident)
    latest_inv = (
        sorted(incident.investigations, key=lambda x: (x.created_at, x.id))[-1]
        if incident.investigations
        else None
    )
    latest_app = (
        sorted(incident.approvals, key=lambda x: (x.created_at, x.id))[-1]
        if incident.approvals
        else None
    )

    report_data = {
        "incident_key": incident.incident_key,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity,
        "status": incident.status.value,
        "created_at": incident.created_at.isoformat(),
        "updated_at": incident.updated_at.isoformat(),
        "latest_investigation": (
            {
                "root_cause": latest_inv.root_cause,
                "confidence": latest_inv.confidence,
                "recommended_action": latest_inv.recommended_action,
                "status": latest_inv.status,
                "cited_evidence_ids": _safe_json_loads(latest_inv.evidence_ids, []),
                "summary": latest_inv.summary,
            }
            if latest_inv
            else None
        ),
        "latest_approval": (
            {
                "action_name": latest_app.action_name,
                "approver_id": latest_app.approver_id,
                "decision": latest_app.decision,
                "executed": bool(latest_app.executed),
            }
            if latest_app
            else None
        ),
        "timeline": timeline,
    }

    if format == "markdown":
        lines = [
            f"# Incident Report: {incident.incident_key}",
            "",
            f"- **Title:** {incident.title}",
            f"- **Severity:** {incident.severity}",
            f"- **Status:** {incident.status.value}",
            f"- **Created:** {incident.created_at.isoformat()}",
            f"- **Updated:** {incident.updated_at.isoformat()}",
            "",
            "## Description",
            incident.description,
            "",
            "## Latest Investigation",
        ]
        if latest_inv:
            lines.extend(
                [
                    f"- **Root Cause:** {latest_inv.root_cause}",
                    f"- **Confidence:** {latest_inv.confidence}",
                    f"- **Recommended Action:** {latest_inv.recommended_action}",
                    f"- **Summary:** {latest_inv.summary}",
                ]
            )
        else:
            lines.append("No investigation recorded yet.")
        lines.extend(["", "## Timeline"])
        for item in timeline:
            lines.append(
                f"- `{item['created_at']}` [{item['kind']}] **{item['event_type']}** by `{item['actor']}`"
            )
        return PlainTextResponse("\n".join(lines), media_type="text/markdown")

    return report_data
