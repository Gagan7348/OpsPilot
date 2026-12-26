"""Incident workflow API: create, investigate, approve/reject, execute, verify, audit."""

import hmac
import json
import logging
from uuid import uuid4
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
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
def execute_remediation(incident_key: str, db: Session = Depends(get_db)) -> dict:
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

    settings = get_settings()
    try:
        resp = httpx.post(
            f"{settings.payment_service_url.rstrip('/')}/admin/remediate/recycle-pool",
            headers={"X-Remediation-Token": settings.remediation_admin_token},
            timeout=10.0,
        )
        resp.raise_for_status()
        _transition(db, incident, IncidentStatus.VERIFYING)
        _record_audit(db, incident.id, "REMEDIATION_EXECUTED", "system", resp.json())
        db.commit()
        return {"incident_key": incident_key, "status": incident.status.value, "remediation": resp.json()}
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
def verify_remediation(incident_key: str, db: Session = Depends(get_db)) -> dict:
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


@router.get("/{incident_key}")
def get_incident(incident_key: str, db: Session = Depends(get_db)) -> dict:
    incident = db.query(Incident).filter_by(incident_key=incident_key).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {
        "incident_key": incident.incident_key,
        "title": incident.title,
        "status": incident.status.value,
        "audit_events": [
            {
                "event_type": e.event_type,
                "actor": e.actor,
                "details": json.loads(e.details),
                "created_at": e.created_at.isoformat(),
            }
            for e in incident.audit_events
        ],
    }
