"""
NeuroGuard AI - Zones & Access Policies API
===========================================
Manage facility zones and deterministic access-control policies.
"""

import json
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.models import AccessPolicy, AuditLog, Zone
from backend.database.session import get_db
from backend.policies.policy_engine import PolicyEngine
from backend.services.auth_service import require_admin, require_viewer

router = APIRouter(prefix="/api/policies", tags=["Policies & Zones"])


class ZoneCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    access_level: Literal["public", "restricted", "high_security"] = "public"
    description: Optional[str] = Field(default=None, max_length=255)


class ZoneResponse(BaseModel):
    id: int
    organization_id: int
    name: str
    access_level: str
    description: Optional[str] = None

    class Config:
        from_attributes = True


class PolicyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    zone_name: str = Field(..., min_length=2, max_length=100)
    required_access_level: Literal["public", "restricted", "high_security"] = "public"
    allow_unidentified: bool = True
    allowed_start_hour: int = Field(default=0, ge=0, le=23)
    allowed_end_hour: int = Field(default=23, ge=0, le=23)
    risk_threshold: int = Field(default=50, ge=0, le=100)


class PolicyResponse(BaseModel):
    id: int
    organization_id: int
    name: str
    zone_name: str
    required_access_level: str
    allow_unidentified: int
    allowed_start_hour: int
    allowed_end_hour: int
    risk_threshold: int
    is_active: int

    class Config:
        from_attributes = True


@router.get("/zones", response_model=List[ZoneResponse])
async def list_zones(
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    org_id = user["org_id"]
    PolicyEngine.ensure_default_policies(db, org_id)
    return db.query(Zone).filter(Zone.organization_id == org_id).order_by(Zone.id.asc()).all()


@router.post("/zones", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
async def create_zone(
    payload: ZoneCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    zone = Zone(
        organization_id=user["org_id"],
        name=payload.name.strip(),
        access_level=payload.access_level,
        description=payload.description,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    db.add(AuditLog(
        organization_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        action="create_zone",
        resource_type="zone",
        resource_id=str(zone.id),
        details_json=json.dumps({"name": zone.name, "access_level": zone.access_level}),
    ))
    db.commit()
    return zone


@router.get("", response_model=List[PolicyResponse])
async def list_policies(
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    org_id = user["org_id"]
    PolicyEngine.ensure_default_policies(db, org_id)
    return db.query(AccessPolicy).filter(AccessPolicy.organization_id == org_id).order_by(AccessPolicy.id.asc()).all()


@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
async def create_policy(
    payload: PolicyCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    policy = AccessPolicy(
        organization_id=user["org_id"],
        name=payload.name.strip(),
        zone_name=payload.zone_name.strip(),
        required_access_level=payload.required_access_level,
        allow_unidentified=int(payload.allow_unidentified),
        allowed_start_hour=payload.allowed_start_hour,
        allowed_end_hour=payload.allowed_end_hour,
        risk_threshold=payload.risk_threshold,
        is_active=1,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)
    db.add(AuditLog(
        organization_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        action="create_policy",
        resource_type="access_policy",
        resource_id=str(policy.id),
        details_json=json.dumps({"name": policy.name, "zone_name": policy.zone_name}),
    ))
    db.commit()
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    policy = (
        db.query(AccessPolicy)
        .filter(AccessPolicy.id == policy_id, AccessPolicy.organization_id == user["org_id"])
        .first()
    )
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    db.delete(policy)
    db.commit()
    return None

