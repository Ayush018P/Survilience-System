"""
NeuroGuard AI - Auth API
=========================
POST /api/login/google  — Authenticate and sync SaaS user
POST /api/logout — Blacklist current token
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.schemas.schemas import GoogleLoginRequest, TokenResponse
from backend.services.auth_service import (
    create_access_token,
    get_current_user,
    get_token_remaining_ttl,
    verify_google_token,
    security_scheme,
)
from backend.services.redis_service import redis_service
from backend.config import settings
from backend.database.session import get_db
from backend.database import crud

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Authentication"])


@router.post("/login/google", response_model=TokenResponse)
async def login_google(request: GoogleLoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate with a Google ID token.
    If the user doesn't exist, create an Organization and AppUser for them.
    """
    idinfo = verify_google_token(request.credential)
    
    if not idinfo:
        raise HTTPException(status_code=401, detail="Invalid Google credential")

    user_email = idinfo.get("email")
    if not user_email:
        raise HTTPException(status_code=400, detail="Google token missing email")

    name = idinfo.get("name", user_email.split("@")[0])
    picture = idinfo.get("picture", "")
    
    # Sync with Database (Multi-Tenancy)
    app_user = crud.get_app_user_by_email(db, user_email)
    if not app_user:
        app_user = crud.create_organization_and_user(db, email=user_email, name=name, picture=picture)

    token = create_access_token(
        subject=user_email,
        organization_id=app_user.organization_id,
        name=name,
        picture=picture,
        role=app_user.role
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        role=app_user.role,
        name=name,
        email=user_email,
        picture=picture,
        organization_id=app_user.organization_id
    )


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    user: dict = Depends(get_current_user),
):
    """
    Logout by blacklisting the current JWT token in Redis.
    """
    token = credentials.credentials
    ttl = get_token_remaining_ttl(token)

    if ttl > 0 and redis_service.is_connected:
        await redis_service.blacklist_token(token, ttl)

    return {"message": "Logged out successfully"}
