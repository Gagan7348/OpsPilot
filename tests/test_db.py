"""Tests for SQLAlchemy models and session management."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opspilot.db.models import AuditEvent, Incident, IncidentStatus
from opspilot.db.session import Base


def test_incident_and_audit_event_creation():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, future=True)

    with Session() as db:
        incident = Incident(
            incident_key="INC-0001",
            title="Test DB pool exhaustion",
            description="Payment service timing out on DB connections.",
            severity="HIGH",
            status=IncidentStatus.NEW,
        )
        db.add(incident)
        db.flush()

        event = AuditEvent(
            incident_id=incident.id,
            event_type="INCIDENT_CREATED",
            actor="pytest",
            details='{"source": "unit_test"}',
        )
        db.add(event)
        db.commit()

        saved = db.query(Incident).filter_by(incident_key="INC-0001").first()
        assert saved is not None
        assert saved.status == IncidentStatus.NEW
        assert len(saved.audit_events) == 1
        assert saved.audit_events[0].event_type == "INCIDENT_CREATED"
