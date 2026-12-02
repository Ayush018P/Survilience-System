"""
NeuroGuard AI - Cameras API
===========================
CRUD endpoints for configuring RTSP CCTV cameras per organization.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.session import get_db
from backend.services.auth_service import require_admin, require_viewer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cameras", tags=["Cameras"])

class CameraCreate(BaseModel):
    name: str
    rtsp_url: str
    location: Optional[str] = None

class CameraResponse(BaseModel):
    id: int
    name: str
    rtsp_url: str
    location: Optional[str] = None
    organization_id: int
    
    class Config:
        from_attributes = True

@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
async def add_camera(
    camera_in: CameraCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    org_id = user.get("org_id")
    camera = crud.create_camera(
        db=db,
        organization_id=org_id,
        name=camera_in.name,
        rtsp_url=camera_in.rtsp_url,
        location=camera_in.location
    )
    return camera

@router.get("", response_model=List[CameraResponse])
async def list_cameras(
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    org_id = user.get("org_id")
    cameras = crud.get_cameras(db, org_id)
    return cameras

@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    org_id = user.get("org_id")
    success = crud.delete_camera(db, org_id, camera_id)
    if not success:
        raise HTTPException(status_code=404, detail="Camera not found")
    return None
