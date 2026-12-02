"""
NeuroGuard AI - Autonomous Incident Triage Agent
=================================================
Event-driven investigation workflow that correlates related events,
evaluates zone policy context, generates a structured Incident Brief,
and persists an auditable AgentRun record.
"""

import json
import time
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.agents.tools import ToolContext, tool_registry
from backend.database.models import AgentRun, Incident


class IncidentTriageAgent:
    """Correlates evidence for an Incident and produces a structured Incident Brief."""

    def triage_incident(
        self,
        db: Session,
        org_id: int,
        incident_id: int,
        actor_email: str = "TriageAgent",
        actor_role: str = "operator",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        ctx = ToolContext(db=db, org_id=org_id, actor_email=actor_email, actor_role=actor_role)
        tool_calls: List[Dict[str, Any]] = []

        inc_res = tool_registry.execute("get_incident_details", {"incident_id": incident_id}, ctx)
        tool_calls.append({"tool": "get_incident_details", "args": {"incident_id": incident_id}, "output": inc_res})
        if not inc_res.get("found"):
            raise ValueError(f"Incident {incident_id} not found")

        inc_data = inc_res["incident"]
        policies_res = tool_registry.execute("get_access_policies", {}, ctx)
        tool_calls.append({"tool": "get_access_policies", "args": {}, "output": policies_res})

        events_res = tool_registry.execute("search_events", {"days": 1, "limit": 15}, ctx)
        tool_calls.append({"tool": "search_events", "args": {"days": 1, "limit": 15}, "output": events_res})

        ev_refs_raw = json.loads(inc_data.get("evidence_refs_json") or "[]")
        evidence_refs = [f"event:{r['event_id']}" for r in ev_refs_raw if r.get("event_id")]
        for r in ev_refs_raw:
            if r.get("snapshot_path"):
                evidence_refs.append(f"snapshot:{r['snapshot_path']}")
            if r.get("video_path"):
                evidence_refs.append(f"dvr:{r['video_path']}")

        uncertainties = []
        if inc_data["event_count"] < 2:
            uncertainties.append("Single-event observation; persistence not yet confirmed.")
        if inc_data["policy_violated"] == "restricted_zone_unidentified_access":
            uncertainties.append("Identity is unverified; subject may be an escorted visitor.")

        brief = {
            "incident_id": inc_data["id"],
            "timestamp": inc_data["created_at"],
            "zone": inc_data["zone_name"],
            "triggering_event": ev_refs_raw[0] if ev_refs_raw else None,
            "applicable_policy": inc_data["policy_violated"],
            "correlated_event_count": inc_data["event_count"],
            "evidence_refs": evidence_refs,
            "uncertainties": uncertainties,
            "recommended_action": inc_data["recommended_action"],
            "human_review_status": inc_data["human_review_status"],
        }

        inc_row = (
            db.query(Incident)
            .filter(Incident.organization_id == org_id, Incident.id == incident_id)
            .first()
        )
        if inc_row:
            if inc_row.status == "open":
                inc_row.status = "investigating"
            inc_row.summary = (
                f"Triage correlated {inc_data['event_count']} event(s) in {inc_data['zone_name']}. "
                f"Policy: {inc_data['policy_violated']}. "
                + (" ".join(uncertainties) if uncertainties else "Evidence is consistent.")
            )
            db.commit()

        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        run = AgentRun(
            organization_id=org_id,
            agent_name="triage_agent",
            trigger_type="event_trigger",
            input_summary=f"Triage Incident #{incident_id} ({inc_data['title']})",
            mode="offline_deterministic",
            tool_calls_json=json.dumps([{"tool": t["tool"], "args": t["args"]} for t in tool_calls]),
            evidence_refs_json=json.dumps(evidence_refs),
            decision_summary=inc_row.summary if inc_row else "",
            status="completed",
            latency_ms=latency,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        return {"run_id": run.id, "brief": brief, "tool_calls": tool_calls, "latency_ms": latency}


triage_agent = IncidentTriageAgent()

