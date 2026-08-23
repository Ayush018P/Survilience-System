"""
NeuroGuard AI - Authentication Service
========================================
JWT-based authentication with static admin credentials.
Supports token creation, verification, and Redis-backed blacklisting.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from passlib.context import CryptContext

from backend.config import settings
from backend.services.redis_service import redis_service

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_scheme = HTTPBearer()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

def verify_google_token(token: str) -> dict:
    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("GOOGLE_CLIENT_ID is not configured on the server")
        
    try:
        idinfo = id_token.verify_oauth2_token(
            token, google_requests.Request(), settings.GOOGLE_CLIENT_ID
        )
        return idinfo
    except ValueError as e:
        logger.error(f"Google token verification failed: {e}")
        return None

def create_access_token(
    subject: str,
    organization_id: int,
    name: str,
    picture: str,
    role: str = "admin",
    expires_delta: Optional[timedelta] = None,
) -> str:
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.JWT_EXPIRE_MINUTES)

    now = datetime.now(timezone.utc)
    expire = now + expires_delta

    payload = {
        "sub": subject,
        "org_id": organization_id,
        "name": name,
        "picture": picture,
        "role": role,
        "iat": now,
        "exp": expire,
    }

    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return token

def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

def get_token_remaining_ttl(token: str) -> int:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        exp = payload.get("exp", 0)
        now = datetime.now(timezone.utc).timestamp()
        return max(int(exp - now), 0)
    except JWTError:
        return 0

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security_scheme)) -> dict:
    token = credentials.credentials
    if redis_service.is_connected:
        if await redis_service.is_token_blacklisted(token):
            raise HTTPException(status_code=401, detail="Token has been revoked")

    payload = decode_token(token)
    email = payload.get("sub")
    org_id = payload.get("org_id")
    
    if not email or not org_id:
        raise HTTPException(status_code=401, detail="Token missing required claims")

    return {
        "sub": email,
        "org_id": org_id,
        "role": payload.get("role", "admin"),
        "name": payload.get("name"),
        "picture": payload.get("picture"),
    }

async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") not in ["admin", "org_owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
