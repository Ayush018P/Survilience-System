"""
NeuroGuard AI - Agentic Operations API
======================================
Exposes the Security Analyst Agent, Incident Triage Agent,
Policy Alert Agent, and auditable AgentRun history.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.agents.analyst_agent import analyst_agent
from backend.agents.policy_agent import policy_agent
from backend.agents.triage_agent import triage_agent
from backend.database.models import AgentRun
from backend.database.session import get_db
from backend.services.auth_service import require_operator, require_viewer

router = APIRouter(prefix="/api/agents", tags=["AI Operations"])


class AnalystQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    use_llm: bool = True


class AgentRunResponse(BaseModel):
    id: int
    organization_id: int
    agent_name: str
    trigger_type: str
    input_summary: str
    mode: str
    tool_calls_json: Optional[str] = None
    evidence_refs_json: Optional[str] = None
    decision_summary: Optional[str] = None
    status: str
    latency_ms: float
    created_at: datetime

    class Config:
        from_attributes = True


@router.post("/analyst/query")
async def query_analyst_agent(
    payload: AnalystQueryRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    """Run an operator investigation via the Tool-Calling Security Analyst Agent."""
    from backend.api.settings import runtime_state
    effective_use_llm = payload.use_llm and not runtime_state.offline_only_mode
    return analyst_agent.investigate(
        db=db,
        org_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        query=payload.query,
        use_llm=effective_use_llm,
    )


@router.post("/triage/{incident_id}")
async def run_incident_triage(
    incident_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    """Run the Autonomous Incident Triage Agent on a specific incident."""
    try:
        return triage_agent.triage_incident(
            db=db,
            org_id=user["org_id"],
            incident_id=incident_id,
            actor_email=user["sub"],
            actor_role=user["role"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/policy/scan")
async def run_policy_scan(
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    """Run the Proactive Policy & Alert Agent to propose pending human approvals."""
    return policy_agent.scan_and_propose(
        db=db,
        org_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
    )


@router.get("/runs", response_model=List[AgentRunResponse])
async def list_agent_runs(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    """List auditable AgentRun execution records for the organization."""
    return (
        db.query(AgentRun)
        .filter(AgentRun.organization_id == user["org_id"])
        .order_by(desc(AgentRun.created_at))
        .limit(limit)
        .all()
    )

