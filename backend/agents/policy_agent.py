"""
NeuroGuard AI - Proactive Policy & Alert Agent
==============================================
Scans open incidents and recurring policy-relevant events to propose
escalation or false-positive review actions via the PendingApproval queue.
Never executes consequential actions without human operator authorization.
"""

import json
import time
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.agents.tools import ToolContext, tool_registry
from backend.database.models import AgentRun, Incident, PendingApproval


class PolicyAlertAgent:
    """Proposes human-supervised alert escalations and false-positive reviews."""

    def scan_and_propose(
        self,
        db: Session,
        org_id: int,
        actor_email: str = "PolicyAgent",
        actor_role: str = "operator",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        ctx = ToolContext(db=db, org_id=org_id, actor_email=actor_email, actor_role=actor_role)
        tool_calls: List[Dict[str, Any]] = []

        inc_res = tool_registry.execute("get_incident_history", {"limit": 25}, ctx)
        tool_calls.append({"tool": "get_incident_history", "args": {"limit": 25}, "output": inc_res})

        proposed: List[Dict[str, Any]] = []
        evidence_refs: List[str] = []

        for inc in inc_res["incidents"]:
            if inc["status"] not in {"open", "investigating"}:
                continue

            existing_pending = (
                db.query(PendingApproval)
                .filter(
                    PendingApproval.organization_id == org_id,
                    PendingApproval.incident_id == inc["id"],
                    PendingApproval.status == "pending",
                )
                .first()
            )
            if existing_pending:
                continue

            if inc["event_count"] >= 3 or inc["severity"] in {"high", "critical"}:
                approval = PendingApproval(
                    organization_id=org_id,
                    incident_id=inc["id"],
                    action_type="escalate_incident",
                    target_type="incident",
                    target_id=inc["id"],
                    rationale=(
                        f"Recurring or high-severity incident (#{inc['id']}, "
                        f"events={inc['event_count']}, severity={inc['severity']}) "
                        f"requires operator escalation review."
                    ),
                    status="pending",
                    requested_by="PolicyAlertAgent",
                )
                db.add(approval)
                db.commit()
                db.refresh(approval)
                proposed.append({"approval_id": approval.id, "incident_id": inc["id"], "action_type": "escalate_incident"})
                evidence_refs.append(f"incident:{inc['id']}")
            elif inc["severity"] == "low" and inc["event_count"] == 1:
                approval = PendingApproval(
                    organization_id=org_id,
                    incident_id=inc["id"],
                    action_type="dismiss_false_positive",
                    target_type="incident",
                    target_id=inc["id"],
                    rationale=f"Low-severity single occurrence (#{inc['id']}) eligible for operator dismissal.",
                    status="pending",
                    requested_by="PolicyAlertAgent",
                )
                db.add(approval)
                db.commit()
                db.refresh(approval)
                proposed.append({"approval_id": approval.id, "incident_id": inc["id"], "action_type": "dismiss_false_positive"})
                evidence_refs.append(f"incident:{inc['id']}")

        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        summary = f"Scanned {inc_res['count']} incident(s); proposed {len(proposed)} human approval action(s)."
        run = AgentRun(
            organization_id=org_id,
            agent_name="policy_agent",
            trigger_type="policy_check",
            input_summary="Scan open incidents for escalation or dismissal proposals",
            mode="offline_deterministic",
            tool_calls_json=json.dumps([{"tool": t["tool"], "args": t["args"]} for t in tool_calls]),
            evidence_refs_json=json.dumps(evidence_refs),
            decision_summary=summary,
            status="completed",
            latency_ms=latency,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        return {"run_id": run.id, "summary": summary, "proposed_approvals": proposed, "latency_ms": latency}


policy_agent = PolicyAlertAgent()

