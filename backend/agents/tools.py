"""
NeuroGuard AI - Validated Agent Tool Registry
=============================================
Provides typed, Pydantic-validated, organization-isolated tools for AI agents.
Never exposes raw biometric vectors, face images, credentials, SQL, or shell access.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.models import AccessPolicy, Camera, Event, Incident, PendingApproval, Zone
from backend.services.benchmark_service import benchmark_service


@dataclass
class ToolContext:
    db: Session
    org_id: int
    actor_email: str
    actor_role: str


class SearchEventsArgs(BaseModel):
    event_type: Optional[str] = Field(default=None, pattern="^(recognized|stranger)$")
    person_name: Optional[str] = Field(default=None, max_length=100)
    days: int = Field(default=7, ge=1, le=30)
    limit: int = Field(default=15, ge=1, le=25)


class IncidentIdArgs(BaseModel):
    incident_id: int = Field(..., ge=1)


class IncidentHistoryArgs(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|investigating|escalated|resolved|dismissed)$")
    severity: Optional[str] = Field(default=None, pattern="^(low|medium|high|critical)$")
    limit: int = Field(default=15, ge=1, le=25)


class AnalyticsArgs(BaseModel):
    days: int = Field(default=7, ge=1, le=30)


class EmptyArgs(BaseModel):
    pass


def tool_search_events(ctx: ToolContext, args: SearchEventsArgs) -> Dict[str, Any]:
    since = datetime.utcnow() - timedelta(days=args.days)
    q = ctx.db.query(Event).filter(Event.organization_id == ctx.org_id, Event.timestamp >= since)
    if args.event_type:
        q = q.filter(Event.event_type == args.event_type)
    if args.person_name:
        q = q.filter(Event.person_name.ilike(f"%{args.person_name.strip()}%"))
    rows = q.order_by(desc(Event.timestamp)).limit(args.limit).all()
    return {
        "count": len(rows),
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "person_name": e.person_name or "Unidentified",
                "confidence": round(float(e.confidence), 3),
                "threat_level": e.threat_level,
                "threat_type": e.threat_type,
                "threat_score": e.threat_score,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            }
            for e in rows
        ],
    }


def tool_get_camera_status(ctx: ToolContext, args: EmptyArgs) -> Dict[str, Any]:
    cams = ctx.db.query(Camera).filter(Camera.organization_id == ctx.org_id).all()
    return {
        "total_cameras": len(cams),
        "cameras": [
            {
                "id": c.id,
                "name": c.name,
                "location": c.location,
                "is_active": bool(c.is_active),
            }
            for c in cams
        ],
    }


def tool_get_incident_details(ctx: ToolContext, args: IncidentIdArgs) -> Dict[str, Any]:
    inc = (
        ctx.db.query(Incident)
        .filter(Incident.organization_id == ctx.org_id, Incident.id == args.incident_id)
        .first()
    )
    if not inc:
        return {"found": False, "error": f"Incident {args.incident_id} not found in organization"}

    approvals = (
        ctx.db.query(PendingApproval)
        .filter(PendingApproval.organization_id == ctx.org_id, PendingApproval.incident_id == inc.id)
        .all()
    )
    return {
        "found": True,
        "incident": {
            "id": inc.id,
            "title": inc.title,
            "zone_name": inc.zone_name,
            "severity": inc.severity,
            "status": inc.status,
            "policy_violated": inc.policy_violated,
            "summary": inc.summary,
            "evidence_refs_json": inc.evidence_refs_json,
            "recommended_action": inc.recommended_action,
            "event_count": inc.event_count,
            "human_review_status": inc.human_review_status,
            "created_at": inc.created_at.isoformat() if inc.created_at else None,
        },
        "approvals": [{"id": a.id, "action_type": a.action_type, "status": a.status} for a in approvals],
    }


def tool_get_incident_history(ctx: ToolContext, args: IncidentHistoryArgs) -> Dict[str, Any]:
    q = ctx.db.query(Incident).filter(Incident.organization_id == ctx.org_id)
    if args.status:
        q = q.filter(Incident.status == args.status)
    if args.severity:
        q = q.filter(Incident.severity == args.severity)
    rows = q.order_by(desc(Incident.updated_at)).limit(args.limit).all()
    return {
        "count": len(rows),
        "incidents": [
            {
                "id": i.id,
                "title": i.title,
                "zone_name": i.zone_name,
                "severity": i.severity,
                "status": i.status,
                "policy_violated": i.policy_violated,
                "event_count": i.event_count,
                "human_review_status": i.human_review_status,
                "updated_at": i.updated_at.isoformat() if i.updated_at else None,
            }
            for i in rows
        ],
    }


def tool_get_security_analytics(ctx: ToolContext, args: AnalyticsArgs) -> Dict[str, Any]:
    total_subjects = crud.count_subjects(ctx.db, ctx.org_id)
    recognized = crud.count_events_by_type(ctx.db, ctx.org_id, "recognized")
    strangers = crud.count_events_by_type(ctx.db, ctx.org_id, "stranger")
    threat_summary = crud.get_threat_analytics_summary(ctx.db, ctx.org_id, days=args.days)
    open_incidents = (
        ctx.db.query(Incident)
        .filter(Incident.organization_id == ctx.org_id, Incident.status.in_(["open", "investigating"]))
        .count()
    )
    return {
        "total_subjects": total_subjects,
        "total_recognized_events": recognized,
        "total_unidentified_events": strangers,
        "open_incidents": open_incidents,
        "threat_summary": threat_summary,
    }


def tool_get_access_policies(ctx: ToolContext, args: EmptyArgs) -> Dict[str, Any]:
    zones = ctx.db.query(Zone).filter(Zone.organization_id == ctx.org_id).all()
    policies = ctx.db.query(AccessPolicy).filter(AccessPolicy.organization_id == ctx.org_id).all()
    return {
        "zones": [{"id": z.id, "name": z.name, "access_level": z.access_level} for z in zones],
        "policies": [
            {
                "id": p.id,
                "name": p.name,
                "zone_name": p.zone_name,
                "required_access_level": p.required_access_level,
                "allow_unidentified": bool(p.allow_unidentified),
                "allowed_hours": f"{p.allowed_start_hour:02d}:00-{p.allowed_end_hour:02d}:00",
                "risk_threshold": p.risk_threshold,
                "is_active": bool(p.is_active),
            }
            for p in policies
        ],
    }


def tool_get_system_health(ctx: ToolContext, args: EmptyArgs) -> Dict[str, Any]:
    active_model = crud.get_active_model(ctx.db)
    return {
        "database": "connected",
        "active_snn_version": active_model.version if active_model else None,
        "active_snn_accuracy": active_model.accuracy if active_model else None,
    }


def tool_get_model_metrics(ctx: ToolContext, args: EmptyArgs) -> Dict[str, Any]:
    active_model = crud.get_active_model(ctx.db)
    latest_bench = benchmark_service.get_latest_benchmark(ctx.org_id)
    return {
        "active_model": {
            "version": active_model.version,
            "accuracy": active_model.accuracy,
            "num_classes": active_model.num_classes,
        } if active_model else None,
        "latest_benchmark_available": latest_bench is not None,
        "benchmark_summary": {
            "validation_status": latest_bench.get("dataset_composition", {}).get("validation_status"),
            "modes": {
                k: {
                    "accuracy": v.get("accuracy"),
                    "f1_macro": v.get("f1_macro"),
                    "avg_latency_ms": v.get("avg_latency_ms"),
                }
                for k, v in (latest_bench.get("modes", {}) if latest_bench else {}).items()
            },
        } if latest_bench else None,
    }


class ToolRegistry:
    """Central validated registry mapping tool names -> (schema, handler, description)."""

    def __init__(self) -> None:
        self._tools: Dict[str, tuple[type[BaseModel], Callable, str]] = {
            "search_events": (SearchEventsArgs, tool_search_events, "Search recent security events by type, person name, or days."),
            "get_camera_status": (EmptyArgs, tool_get_camera_status, "List configured cameras and their active status."),
            "get_incident_details": (IncidentIdArgs, tool_get_incident_details, "Retrieve detailed incident record, evidence refs, and approvals."),
            "get_incident_history": (IncidentHistoryArgs, tool_get_incident_history, "List recent security incidents filtered by status or severity."),
            "get_security_analytics": (AnalyticsArgs, tool_get_security_analytics, "Get organization-level recognition, incident, and threat analytics."),
            "get_access_policies": (EmptyArgs, tool_get_access_policies, "List facility zones and deterministic access policies."),
            "get_system_health": (EmptyArgs, tool_get_system_health, "Check database and active SNN model health."),
            "get_model_metrics": (EmptyArgs, tool_get_model_metrics, "Retrieve active SNN model info and latest benchmark metrics."),
        }

    def openai_schemas(self) -> List[Dict[str, Any]]:
        """Export OpenAI/Groq-compatible function tool definitions."""
        defs = []
        for name, (model_cls, _, desc_text) in self._tools.items():
            defs.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc_text,
                    "parameters": model_cls.model_json_schema(),
                },
            })
        return defs

    def execute(self, name: str, raw_args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
        if name not in self._tools:
            raise ValueError(f"Unauthorized or unknown tool: {name}")
        model_cls, handler, _ = self._tools[name]
        validated = model_cls.model_validate(raw_args or {})
        return handler(ctx, validated)


tool_registry = ToolRegistry()

