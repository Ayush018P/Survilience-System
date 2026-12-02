"""
NeuroGuard AI - Durable Event-to-Incident Processor
====================================================
Evaluates persisted security events against deterministic AccessPolicies,
deduplicates recurring incidents, and creates PendingApprovals for human review.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.database.models import Event, Incident, PendingApproval, Subject
from backend.policies.policy_engine import PolicyEngine, PolicyEvaluation

logger = logging.getLogger(__name__)


def process_security_event(
    db: Session,
    org_id: int,
    event: Event,
    zone_name: str = "Main Lobby",
    camera_id: Optional[int] = None,
    detected_objects: Optional[List[str]] = None,
    dedup_window_minutes: int = 5,
) -> Tuple[PolicyEvaluation, Optional[Incident]]:
    """
    Transactionally evaluate a security event against zone policies and
    create or update a deduplicated Incident when policy rules trigger.
    """
    PolicyEngine.ensure_default_policies(db, org_id)

    subject_zone = "public"
    subject_risk = 0
    if event.subject_id:
        subj = (
            db.query(Subject)
            .filter(Subject.organization_id == org_id, Subject.id == event.subject_id)
            .first()
        )
        if subj:
            subject_zone = subj.zone_access_level
            subject_risk = subj.risk_level

    is_stranger = event.event_type == "stranger" or event.subject_id is None
    ev_hour = event.timestamp.hour if event.timestamp else datetime.utcnow().hour

    evaluation = PolicyEngine.evaluate(
        db=db,
        org_id=org_id,
        zone_name=zone_name,
        outcome="unidentified" if is_stranger else "recognized",
        is_stranger=is_stranger,
        subject_name=event.person_name or "Unidentified",
        subject_zone_access=subject_zone,
        subject_risk_level=subject_risk,
        event_hour=ev_hour,
        detected_objects=detected_objects,
    )

    if not evaluation.create_incident:
        return evaluation, None

    cutoff = datetime.utcnow() - timedelta(minutes=dedup_window_minutes)
    existing = (
        db.query(Incident)
        .filter(
            Incident.organization_id == org_id,
            Incident.zone_name == zone_name,
            Incident.policy_violated == evaluation.policy_violated,
            Incident.subject_id == event.subject_id,
            Incident.status.in_(["open", "investigating"]),
            Incident.updated_at >= cutoff,
        )
        .order_by(Incident.updated_at.desc())
        .first()
    )

    ev_ref = {
        "event_id": event.id,
        "timestamp": event.timestamp.isoformat() if event.timestamp else None,
        "snapshot_path": event.snapshot_path,
        "video_path": event.video_path,
    }

    if existing:
        refs = json.loads(existing.evidence_refs_json or "[]")
        if not any(r.get("event_id") == event.id for r in refs):
            refs.append(ev_ref)
            existing.evidence_refs_json = json.dumps(refs)
            existing.event_count = len(refs)
            existing.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(existing)
        return evaluation, existing

    incident = Incident(
        organization_id=org_id,
        camera_id=camera_id,
        zone_name=zone_name,
        trigger_event_id=event.id,
        subject_id=event.subject_id,
        title=evaluation.title,
        severity=evaluation.severity,
        status="open",
        policy_violated=evaluation.policy_violated,
        summary=evaluation.rationale,
        evidence_refs_json=json.dumps([ev_ref]),
        recommended_action=evaluation.recommended_action,
        event_count=1,
        human_review_status="pending",
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    if evaluation.severity in {"high", "critical"}:
        approval = PendingApproval(
            organization_id=org_id,
            incident_id=incident.id,
            action_type="escalate_incident",
            target_type="incident",
            target_id=incident.id,
            rationale=f"Deterministic policy '{evaluation.policy_violated}' triggered: {evaluation.rationale}",
            status="pending",
            requested_by="PolicyEngine",
        )
        db.add(approval)
        db.commit()

    return evaluation, incident

