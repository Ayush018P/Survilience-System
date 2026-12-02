"""
Phase 3 Tests: Deterministic Policy Engine, Unknown Identity Handling,
Incident Deduplication, Human Approval Gate, and Audit Logging.
"""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.models import AuditLog, Base, Event, Incident, PendingApproval, Subject
from backend.database.session import get_db
from backend.main import app
from backend.services.event_processor import process_security_event


@pytest.fixture()
def phase3_env():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup",
            json={
                "organization_name": "SecOps Org",
                "name": "Admin",
                "email": "admin@secops.local",
                "password": "Password123!",
            },
        )
        token = setup.json()["access_token"]
        yield client, TestingSessionLocal, {"Authorization": f"Bearer {token}"}

    app.dependency_overrides.clear()
    engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def test_unknown_identity_public_vs_restricted_and_deduplication(phase3_env):
    client, SessionLocal, headers = phase3_env

    with SessionLocal() as db:
        # 1. Unidentified person in public Main Lobby -> NO incident created
        ev_public = Event(
            organization_id=1,
            subject_id=None,
            event_type="stranger",
            person_name="Unidentified",
            confidence=0.40,
        )
        db.add(ev_public)
        db.commit()
        db.refresh(ev_public)

        eval_pub, inc_pub = process_security_event(db, org_id=1, event=ev_public, zone_name="Main Lobby")
        assert eval_pub.create_incident is False
        assert inc_pub is None

        # 2. Unidentified person in restricted Server Room -> incident created
        ev_rest1 = Event(
            organization_id=1,
            subject_id=None,
            event_type="stranger",
            person_name="Unidentified",
            confidence=0.35,
        )
        ev_rest2 = Event(
            organization_id=1,
            subject_id=None,
            event_type="stranger",
            person_name="Unidentified",
            confidence=0.38,
        )
        db.add_all([ev_rest1, ev_rest2])
        db.commit()
        db.refresh(ev_rest1)
        db.refresh(ev_rest2)

        eval_r1, inc_r1 = process_security_event(db, org_id=1, event=ev_rest1, zone_name="Server Room")
        eval_r2, inc_r2 = process_security_event(db, org_id=1, event=ev_rest2, zone_name="Server Room")
        assert eval_r1.create_incident is True
        assert eval_r1.policy_violated == "restricted_zone_unidentified_access"
        assert inc_r1 is not None and inc_r2 is not None
        # Deduplicated into the same incident
        assert inc_r1.id == inc_r2.id
        assert inc_r2.event_count == 2

        # 3. Recognized subject lacking Server Room clearance -> high severity + PendingApproval
        subj = Subject(
            organization_id=1,
            name="Intern Bob",
            employee_id="INT-1",
            department="Ops",
            zone_access_level="public",
            risk_level=0,
        )
        db.add(subj)
        db.commit()
        db.refresh(subj)

        ev_unauth = Event(
            organization_id=1,
            subject_id=subj.id,
            event_type="recognized",
            person_name="Intern Bob",
            confidence=0.92,
        )
        db.add(ev_unauth)
        db.commit()
        db.refresh(ev_unauth)

        eval_u, inc_u = process_security_event(db, org_id=1, event=ev_unauth, zone_name="Server Room")
        assert eval_u.policy_violated == "unauthorized_zone_access"
        assert inc_u.severity == "high"
        approvals = db.query(PendingApproval).filter(PendingApproval.incident_id == inc_u.id).all()
        assert len(approvals) == 1
        approval_id = approvals[0].id

    # Human approval decision via REST API + AuditLog verification
    res = client.post(
        f"/api/approvals/{approval_id}/decide",
        headers=headers,
        json={"decision": "approved", "note": "Verified unauthorized entry; escalated to floor lead."},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "approved"

    incidents = client.get("/api/incidents", headers=headers).json()
    assert len(incidents) == 2

    with SessionLocal() as db:
        logs = db.query(AuditLog).filter(AuditLog.action == "decide_approval").all()
        assert len(logs) == 1

