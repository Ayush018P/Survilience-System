"""
NeuroGuard AI - Authentication & User Management API
===================================================
Provides secure first-run administrator onboarding, JWT login,
session inspection, and organization-scoped RBAC user management.
"""

import logging
import threading
from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.models import AppUser, Organization
from backend.database.session import get_db
from backend.services.auth_service import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
_setup_lock = threading.Lock()


class SetupRequest(BaseModel):
    organization_name: str = Field(default="NeuroGuard Operations", min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)


class CreateAppUserRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=72)
    role: Literal["admin", "operator", "viewer"] = "operator"


class UserProfileResponse(BaseModel):
    id: int
    email: str
    name: str
    role: str
    organization_id: int

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


@router.get("/setup-status")
async def get_setup_status(db: Session = Depends(get_db)):
    """Check whether initial administrator onboarding has been completed."""
    user_count = db.query(AppUser).count()
    return {"initialized": user_count > 0}


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def initial_admin_setup(request: SetupRequest, db: Session = Depends(get_db)):
    """
    One-time secure administrator onboarding.
    Only succeeds when zero application users exist in the database.
    """
    with _setup_lock:
        if db.query(AppUser).count() > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="System is already initialized. Please sign in.",
            )

        org = db.query(Organization).filter(Organization.id == 1).first()
        if not org:
            org = Organization(name=request.organization_name)
            db.add(org)
            db.commit()
            db.refresh(org)
        else:
            org.name = request.organization_name
            db.commit()

        admin_user = AppUser(
            email=request.email.strip().lower(),
            password_hash=hash_password(request.password),
            name=request.name.strip(),
            role="admin",
            organization_id=org.id,
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)

    token = create_access_token(
        {
            "sub": admin_user.email,
            "org_id": admin_user.organization_id,
            "role": admin_user.role,
            "user_id": admin_user.id,
        }
    )
    logger.info(f"Initial administrator onboarded for org_id={org.id}: {admin_user.email}")
    return TokenResponse(access_token=token, user=UserProfileResponse.model_validate(admin_user))


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate an operator or administrator with email and password."""
    email_norm = request.email.strip().lower()
    app_user = db.query(AppUser).filter(AppUser.email == email_norm).first()

    if not app_user or not verify_password(request.password, app_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(
        {
            "sub": app_user.email,
            "org_id": app_user.organization_id,
            "role": app_user.role,
            "user_id": app_user.id,
        }
    )
    logger.info(f"User signed in: {app_user.email} (role={app_user.role}, org_id={app_user.organization_id})")
    return TokenResponse(access_token=token, user=UserProfileResponse.model_validate(app_user))


@router.get("/me", response_model=UserProfileResponse)
async def get_me(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the currently authenticated user's profile."""
    app_user = db.query(AppUser).filter(AppUser.id == user["user_id"]).first()
    if not app_user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserProfileResponse.model_validate(app_user)


@router.get("/users", response_model=List[UserProfileResponse])
async def list_org_users(
    user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """List all application users in the administrator's organization."""
    users = (
        db.query(AppUser)
        .filter(AppUser.organization_id == user["org_id"])
        .order_by(AppUser.id.asc())
        .all()
    )
    return [UserProfileResponse.model_validate(u) for u in users]


@router.post("/users", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_org_user(
    request: CreateAppUserRequest,
    user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a new application user within the administrator's organization."""
    email_norm = request.email.strip().lower()
    if db.query(AppUser).filter(AppUser.email == email_norm).first():
        raise HTTPException(status_code=409, detail="Email is already registered")

    new_user = AppUser(
        email=email_norm,
        password_hash=hash_password(request.password),
        name=request.name.strip(),
        role=request.role,
        organization_id=user["org_id"],
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return UserProfileResponse.model_validate(new_user)


@router.delete("/users/{target_user_id}")
async def delete_org_user(
    target_user_id: int,
    user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Remove an application user from the administrator's organization."""
    if target_user_id == user["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot delete your own active account")

    target = (
        db.query(AppUser)
        .filter(AppUser.id == target_user_id, AppUser.organization_id == user["org_id"])
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(target)
    db.commit()
    return {"message": f"User {target_user_id} deleted"}
