"""
NeuroGuard AI - Authentication & RBAC Service
=============================================
Provides bcrypt password hashing, HS256 JWT token issuance/validation,
role-based access control (admin, operator, viewer), and WebSocket auth.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import AppUser
from backend.database.session import get_db

logger = logging.getLogger(__name__)

VALID_ROLES = {"admin", "operator", "viewer"}
security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt (UTF-8, truncated to 72 bytes per bcrypt spec)."""
    pwd_bytes = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not hashed_password:
        return False
    try:
        pwd_bytes = plain_password.encode("utf-8")[:72]
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Issue a signed JWT access token with expiration."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        if not payload.get("sub") or payload.get("org_id") is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token payload",
            )
        return payload
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def _user_to_claims(app_user: AppUser) -> dict:
    return {
        "user_id": app_user.id,
        "sub": app_user.email,
        "org_id": app_user.organization_id,
        "role": app_user.role,
        "name": app_user.name,
        "picture": app_user.picture or "",
    }


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> dict:
    """Validate Bearer JWT and return the authenticated user's claims from the database."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    email = payload.get("sub")
    app_user = db.query(AppUser).filter(AppUser.email == email).first()
    if not app_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _user_to_claims(app_user)


def require_roles(*allowed_roles: str) -> Callable:
    """FastAPI dependency factory enforcing role-based access control."""

    async def _role_guard(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return user

    return _role_guard


require_admin = require_roles("admin")
require_operator = require_roles("admin", "operator")
require_viewer = require_roles("admin", "operator", "viewer")


def verify_ws_token(token: Optional[str], db: Session) -> dict:
    """Validate a WebSocket query token and return authenticated user claims."""
    if not token:
        raise ValueError("Missing authentication token")
    payload = decode_access_token(token)
    email = payload.get("sub")
    app_user = db.query(AppUser).filter(AppUser.email == email).first()
    if not app_user:
        raise ValueError("User account not found")
    return _user_to_claims(app_user)
