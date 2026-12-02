"""
NeuroGuard AI - Deterministic Access Policy Engine
===================================================
Evaluates recognition outcomes and context against explicit organization policies.
An unidentified person is NOT treated as an automatic threat in public zones.
"""

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.database.models import AccessPolicy, Zone

ACCESS_RANK = {
    "public": 1,
    "restricted": 2,
    "high_security": 3,
}


@dataclass
class PolicyEvaluation:
    create_incident: bool
    severity: str  # low | medium | high | critical
    policy_violated: Optional[str]
    title: str
    rationale: str
    recommended_action: str


class PolicyEngine:
    """Deterministic, auditable policy evaluator."""

    @staticmethod
    def ensure_default_policies(db: Session, org_id: int) -> None:
        """Seed baseline zone & policy records for an organization if none exist."""
        if db.query(Zone).filter(Zone.organization_id == org_id).count() == 0:
            db.add_all([
                Zone(organization_id=org_id, name="Main Lobby", access_level="public", description="General public reception"),
                Zone(organization_id=org_id, name="Server Room", access_level="restricted", description="Authorized engineering personnel only"),
                Zone(organization_id=org_id, name="Vault & Core", access_level="high_security", description="High-security restricted facility"),
            ])
            db.commit()

        if db.query(AccessPolicy).filter(AccessPolicy.organization_id == org_id).count() == 0:
            db.add_all([
                AccessPolicy(
                    organization_id=org_id,
                    name="Public Lobby Baseline",
                    zone_name="Main Lobby",
                    required_access_level="public",
                    allow_unidentified=1,
                    allowed_start_hour=0,
                    allowed_end_hour=23,
                    risk_threshold=50,
                ),
                AccessPolicy(
                    organization_id=org_id,
                    name="Restricted Server Room Policy",
                    zone_name="Server Room",
                    required_access_level="restricted",
                    allow_unidentified=0,
                    allowed_start_hour=6,
                    allowed_end_hour=22,
                    risk_threshold=40,
                ),
            ])
            db.commit()

    @staticmethod
    def evaluate(
        db: Session,
        org_id: int,
        zone_name: str,
        outcome: str,
        is_stranger: bool,
        subject_name: Optional[str],
        subject_zone_access: str,
        subject_risk_level: int,
        event_hour: int,
        detected_objects: Optional[List[str]] = None,
    ) -> PolicyEvaluation:
        """
        Evaluate a recognition event against active zone policies.
        Deterministic and explainable; unknown identity alone in a public zone
        does not trigger an incident.
        """
        detected_objects = detected_objects or []
        policy = (
            db.query(AccessPolicy)
            .filter(
                AccessPolicy.organization_id == org_id,
                AccessPolicy.zone_name == zone_name,
                AccessPolicy.is_active == 1,
            )
            .first()
        )

        req_level = policy.required_access_level if policy else "public"
        allow_unidentified = bool(policy.allow_unidentified) if policy else True
        start_h = policy.allowed_start_hour if policy else 0
        end_h = policy.allowed_end_hour if policy else 23
        risk_thresh = policy.risk_threshold if policy else 50

        # 1. Watchlist / high-risk enrolled subject
        if not is_stranger and subject_risk_level >= risk_thresh:
            return PolicyEvaluation(
                create_incident=True,
                severity="high",
                policy_violated="watchlist_presence",
                title=f"Watchlist Subject Detected in {zone_name}: {subject_name}",
                rationale=f"Subject risk_level ({subject_risk_level}) >= policy threshold ({risk_thresh}).",
                recommended_action="Verify operator authorization and review live feed.",
            )

        # 2. Unidentified or uncertain person in a restricted zone
        if is_stranger and (not allow_unidentified or ACCESS_RANK.get(req_level, 1) > 1):
            return PolicyEvaluation(
                create_incident=True,
                severity="high" if req_level == "high_security" else "medium",
                policy_violated="restricted_zone_unidentified_access",
                title=f"Unidentified Presence in Restricted Zone ({zone_name})",
                rationale=f"Zone '{zone_name}' requires '{req_level}' clearance (allow_unidentified={allow_unidentified}).",
                recommended_action="Dispatch security verification or confirm visitor escort.",
            )

        # 3. Recognized subject lacking zone clearance
        if not is_stranger and ACCESS_RANK.get(subject_zone_access, 1) < ACCESS_RANK.get(req_level, 1):
            return PolicyEvaluation(
                create_incident=True,
                severity="high",
                policy_violated="unauthorized_zone_access",
                title=f"Unauthorized Zone Entry by {subject_name} in {zone_name}",
                rationale=f"Subject clearance '{subject_zone_access}' is below required '{req_level}'.",
                recommended_action="Review access permissions and notify facility supervisor.",
            )

        # 4. After-hours access check
        in_hours = (
            (start_h <= event_hour <= end_h)
            if start_h <= end_h
            else (event_hour >= start_h or event_hour <= end_h)
        )
        if not in_hours and ACCESS_RANK.get(req_level, 1) > 1:
            return PolicyEvaluation(
                create_incident=True,
                severity="medium",
                policy_violated="after_hours_access",
                title=f"After-Hours Access in {zone_name}",
                rationale=f"Event hour ({event_hour}:00) is outside permitted window ({start_h}:00-{end_h}:00).",
                recommended_action="Confirm scheduled maintenance or after-hours authorization.",
            )

        # 5. Unidentified person in public zone -> informational only, NOT a threat
        if is_stranger:
            return PolicyEvaluation(
                create_incident=False,
                severity="low",
                policy_violated=None,
                title=f"Unidentified Visitor in {zone_name}",
                rationale="Unidentified presence in public zone is permitted for informational logging only.",
                recommended_action="No action required.",
            )

        return PolicyEvaluation(
            create_incident=False,
            severity="low",
            policy_violated=None,
            title=f"Authorized Entry: {subject_name}",
            rationale="Subject meets zone access level and schedule policy.",
            recommended_action="No action required.",
        )

