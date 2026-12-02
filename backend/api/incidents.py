"""
NeuroGuard AI - Incident Center & Human Approvals API
======================================================
Provides incident triage queues, human review workflows,
pending action approvals, and immutable audit logging.
"""

import json
from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.database.models import AuditLog, Incident, PendingApproval
from backend.database.session import get_db
from backend.services.auth_service import require_operator, require_viewer

router = APIRouter(prefix="/api", tags=["Incidents & Approvals"])


class IncidentResponse(BaseModel):
    id: int
    organization_id: int
    camera_id: Optional[int] = None
    zone_name: str
    trigger_event_id: Optional[int] = None
    subject_id: Optional[int] = None
    title: str
    severity: str
    status: str
    policy_violated: Optional[str] = None
    summary: Optional[str] = None
    evidence_refs_json: Optional[str] = None
    recommended_action: Optional[str] = None
    event_count: int
    human_review_status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class IncidentReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    status: Literal["investigating", "escalated", "resolved", "dismissed"] = "resolved"
    note: Optional[str] = Field(default=None, max_length=500)


class ApprovalResponse(BaseModel):
    id: int
    organization_id: int
    incident_id: Optional[int] = None
    action_type: str
    target_type: str
    target_id: int
    rationale: str
    status: str
    requested_by: str
    decided_by: Optional[str] = None
    decision_note: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: Optional[str] = Field(default=None, max_length=500)


@router.get("/incidents", response_model=List[IncidentResponse])
async def list_incidents(
    status_filter: Optional[str] = Query(None, alias="status"),
    severity: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    q = db.query(Incident).filter(Incident.organization_id == user["org_id"])
    if status_filter:
        q = q.filter(Incident.status == status_filter)
    if severity:
        q = q.filter(Incident.severity == severity)
    return q.order_by(desc(Incident.updated_at)).limit(limit).all()


@router.get("/incidents/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    inc = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == user["org_id"])
        .first()
    )
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return inc


@router.post("/incidents/{incident_id}/review", response_model=IncidentResponse)
async def review_incident(
    incident_id: int,
    payload: IncidentReviewRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    inc = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == user["org_id"])
        .first()
    )
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    inc.human_review_status = payload.decision
    inc.status = payload.status
    inc.reviewed_by = user["sub"]
    inc.reviewed_at = datetime.utcnow()
    inc.updated_at = datetime.utcnow()

    db.add(AuditLog(
        organization_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        action="review_incident",
        resource_type="incident",
        resource_id=str(inc.id),
        details_json=json.dumps({"decision": payload.decision, "status": payload.status, "note": payload.note}),
    ))
    db.commit()
    db.refresh(inc)
    return inc


@router.get("/approvals", response_model=List[ApprovalResponse])
async def list_approvals(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    q = db.query(PendingApproval).filter(PendingApproval.organization_id == user["org_id"])
    if status_filter:
        q = q.filter(PendingApproval.status == status_filter)
    return q.order_by(desc(PendingApproval.created_at)).limit(100).all()


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalResponse)
async def decide_approval(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    approval = (
        db.query(PendingApproval)
        .filter(PendingApproval.id == approval_id, PendingApproval.organization_id == user["org_id"])
        .first()
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if approval.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval already {approval.status}")

    approval.status = payload.decision
    approval.decided_by = user["sub"]
    approval.decision_note = payload.note
    approval.decided_at = datetime.utcnow()

    if approval.incident_id:
        inc = (
            db.query(Incident)
            .filter(Incident.id == approval.incident_id, Incident.organization_id == user["org_id"])
            .first()
        )
        if inc:
            inc.human_review_status = payload.decision
            inc.status = "escalated" if payload.decision == "approved" else "dismissed"
            inc.reviewed_by = user["sub"]
            inc.reviewed_at = datetime.utcnow()
            inc.updated_at = datetime.utcnow()

    db.add(AuditLog(
        organization_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        action="decide_approval",
        resource_type="pending_approval",
        resource_id=str(approval.id),
        details_json=json.dumps({"decision": payload.decision, "note": payload.note}),
    ))
    db.commit()
    db.refresh(approval)
    return approval

