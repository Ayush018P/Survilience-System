"""
NeuroGuard AI - Users/Subjects API
===================================
CRUD endpoints for registered subjects (faces).
"""

import logging
import uuid
from pathlib import Path
from typing import List, Optional

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from PIL import Image
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import crud
from backend.database.session import get_db
from backend.schemas.schemas import (
    SubjectCreate,
    SubjectListResponse,
    SubjectResponse,
    SubjectUpdate,
)
from backend.services.auth_service import require_admin, require_operator, require_viewer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users", tags=["Subjects"])


def _subject_to_response(subject, db: Session) -> SubjectResponse:
    embeddings = crud.get_subject_embeddings(db, subject.organization_id, subject.id)
    centroid = crud.get_subject_centroid(db, subject.organization_id, subject.id)
    return SubjectResponse(
        id=subject.id,
        name=subject.name,
        employee_id=subject.employee_id,
        department=subject.department,
        role=subject.role,
        risk_level=subject.risk_level,
        watchlist_reason=subject.watchlist_reason,
        zone_access_level=subject.zone_access_level,
        photo_path=subject.photo_path,
        embedding_count=len(embeddings),
        has_centroid=centroid is not None,
        organization_id=subject.organization_id,
        created_at=subject.created_at,
    )


@router.post("/register", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
async def register_subject(
    name: str = Form(...),
    employee_id: str = Form(...),
    department: str = Form(...),
    role: str = Form(default="employee"),
    risk_level: int = Form(default=0),
    watchlist_reason: Optional[str] = Form(default=None),
    zone_access_level: str = Form(default="public"),
    session_id: str = Form(default="session_1"),
    lighting: str = Form(default="normal"),
    pose: str = Form(default="frontal"),
    photos: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    org_id = user.get("org_id")
    
    existing = crud.get_subject_by_employee_id(db, org_id, employee_id)
    if existing:
        raise HTTPException(status_code=409, detail=f"Employee ID '{employee_id}' is already registered")

    if len(photos) < 1:
        raise HTTPException(status_code=400, detail="At least 1 photo is required")

    photo_dir = Path(settings.PHOTO_DIR) / str(org_id) / employee_id
    photo_dir.mkdir(parents=True, exist_ok=True)

    photo_path = None
    saved_paths = []

    for i, photo in enumerate(photos):
        if photo.content_type not in ["image/jpeg", "image/png", "image/webp"]:
            continue

        filename = f"{employee_id}_{i}_{uuid.uuid4().hex[:8]}.jpg"
        file_path = photo_dir / filename
        content = await photo.read()

        with open(file_path, "wb") as f:
            f.write(content)
        saved_paths.append(str(file_path))

        if i == 0:
            photo_path = str(file_path)

    if not saved_paths:
        raise HTTPException(status_code=400, detail="No valid image files were uploaded")

    db_subject = crud.create_subject(
        db=db,
        organization_id=org_id,
        name=name,
        employee_id=employee_id,
        department=department,
        role=role,
        risk_level=risk_level,
        watchlist_reason=watchlist_reason,
        zone_access_level=zone_access_level,
        photo_path=photo_path,
    )

    try:
        from backend.ai.pipeline import get_pipeline
        pipeline = get_pipeline()
        all_embeddings = []

        for img_path in saved_paths:
            img = Image.open(img_path).convert("RGB")
            img_np = np.array(img)
            faces = pipeline.detector.detect_and_crop(img_np)

            if faces:
                face = faces[0]
                h_img, w_img = img_np.shape[:2]
                crop_rgb = img_np[max(0, face.bbox.y1):min(h_img, face.bbox.y2), max(0, face.bbox.x1):min(w_img, face.bbox.x2)]
                q_rep = pipeline.quality_assessor.assess_face_crop(crop_rgb)
                if not q_rep.is_acceptable:
                    logger.info(f"Skipped low-quality enrollment photo for {name}: {q_rep.rejection_reason}")
                    continue

                embedding = pipeline.embedder.extract(face.tensor)
                # Near-duplicate guard (cosine > 0.995)
                if any(float(np.dot(embedding, prev)) > 0.995 for prev in all_embeddings):
                    logger.info(f"Skipped near-duplicate enrollment photo for {name}")
                    continue
                all_embeddings.append(embedding)

        if all_embeddings:
            embeddings_array = np.array(all_embeddings)
            centroid = pipeline.embedder.compute_centroid(embeddings_array)

            from backend.database.models import Embedding as EmbModel
            for vec in embeddings_array:
                db.add(EmbModel(
                    organization_id=org_id,
                    subject_id=db_subject.id,
                    vector=vec,
                    is_centroid=0,
                    session_id=session_id,
                    lighting=lighting,
                    pose=pose,
                    quality_score=1.0,
                    is_synthetic=0,
                ))
            db.add(EmbModel(
                organization_id=org_id,
                subject_id=db_subject.id,
                vector=centroid,
                is_centroid=1,
                session_id=session_id,
                lighting=lighting,
                pose=pose,
                quality_score=1.0,
                is_synthetic=0,
            ))
            db.commit()

            from backend.services.redis_service import redis_service
            # Redis key is now string
            await redis_service.cache_centroid(f"{org_id}:{db_subject.id}", centroid, name)
            logger.info(f"Registered {name}: {len(all_embeddings)} embeddings extracted")
        else:
            logger.warning(f"No faces detected in uploaded photos for {name}")

    except Exception as e:
        logger.error(f"Face embedding extraction failed: {e}")

    return _subject_to_response(db_subject, db)


@router.get("", response_model=SubjectListResponse)
async def list_subjects(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    org_id = user.get("org_id")
    if search:
        subjects = crud.search_subjects(db, org_id, search)
    else:
        subjects = crud.get_all_subjects(db, org_id, skip=skip, limit=limit)

    total = crud.count_subjects(db, org_id)

    return SubjectListResponse(
        subjects=[_subject_to_response(u, db) for u in subjects],
        total=total,
    )


@router.get("/{subject_id}", response_model=SubjectResponse)
async def get_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    org_id = user.get("org_id")
    db_subject = crud.get_subject(db, org_id, subject_id)
    if db_subject is None:
        raise HTTPException(status_code=404, detail=f"Subject {subject_id} not found")
    return _subject_to_response(db_subject, db)


@router.put("/{subject_id}", response_model=SubjectResponse)
async def update_subject(
    subject_id: int,
    update: SubjectUpdate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    org_id = user.get("org_id")
    db_subject = crud.update_subject(
        db,
        org_id,
        subject_id,
        name=update.name,
        department=update.department,
        role=update.role,
        risk_level=update.risk_level,
        watchlist_reason=update.watchlist_reason,
        zone_access_level=update.zone_access_level,
    )
    if db_subject is None:
        raise HTTPException(status_code=404, detail=f"Subject {subject_id} not found")
    return _subject_to_response(db_subject, db)


@router.delete("/{subject_id}")
async def delete_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    org_id = user.get("org_id")
    from backend.services.redis_service import redis_service
    await redis_service.invalidate_centroid(f"{org_id}:{subject_id}")

    success = crud.delete_subject(db, org_id, subject_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Subject {subject_id} not found")

    return {"message": f"Subject {subject_id} deleted successfully"}
