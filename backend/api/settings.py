"""
NeuroGuard AI - System Settings & Diagnostics API
=================================================
Provides non-sensitive runtime configuration, threshold tuning,
LLM online/offline mode toggle, and audit-logged updates.
Never exposes API keys or JWT secrets.
"""

import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import AuditLog
from backend.database.session import get_db
from backend.services.auth_service import require_admin, require_viewer

router = APIRouter(prefix="/api/settings", tags=["System Settings"])


class RuntimeSettingsState:
    inference_mode: str = "adaptive_hybrid"
    offline_only_mode: bool = False
    data_retention_days: int = 30


runtime_state = RuntimeSettingsState()


class SettingsUpdateRequest(BaseModel):
    recognition_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    snn_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    min_face_size: Optional[int] = Field(default=None, ge=20, le=200)
    num_spike_steps: Optional[int] = Field(default=None, ge=10, le=200)
    inference_mode: Optional[Literal["cnn_baseline", "snn_only", "static_hybrid", "adaptive_hybrid"]] = None
    offline_only_mode: Optional[bool] = None
    data_retention_days: Optional[int] = Field(default=None, ge=1, le=365)


@router.get("")
async def get_system_settings(user: dict = Depends(require_viewer)):
    """Return non-sensitive runtime settings and LLM provider availability."""
    return {
        "recognition_threshold": settings.RECOGNITION_THRESHOLD,
        "snn_weight": settings.SNN_WEIGHT,
        "cosine_weight": settings.COSINE_WEIGHT,
        "min_face_size": settings.MIN_FACE_SIZE,
        "num_spike_steps": settings.NUM_SPIKE_STEPS,
        "face_image_size": settings.FACE_IMAGE_SIZE,
        "inference_mode": runtime_state.inference_mode,
        "offline_only_mode": runtime_state.offline_only_mode,
        "groq_configured": bool(settings.GROQ_API_KEY),
        "llm_model": "openai/gpt-oss-20b" if settings.GROQ_API_KEY else "none",
        "data_retention_days": runtime_state.data_retention_days,
    }


@router.put("")
async def update_system_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    """Update runtime AI thresholds and operational modes (Admin only)."""
    changes = {}
    if payload.recognition_threshold is not None:
        settings.RECOGNITION_THRESHOLD = payload.recognition_threshold
        changes["recognition_threshold"] = payload.recognition_threshold
    if payload.snn_weight is not None:
        settings.SNN_WEIGHT = payload.snn_weight
        settings.COSINE_WEIGHT = round(1.0 - payload.snn_weight, 4)
        changes["snn_weight"] = payload.snn_weight
    if payload.min_face_size is not None:
        settings.MIN_FACE_SIZE = payload.min_face_size
        changes["min_face_size"] = payload.min_face_size
    if payload.num_spike_steps is not None:
        settings.NUM_SPIKE_STEPS = payload.num_spike_steps
        changes["num_spike_steps"] = payload.num_spike_steps
    if payload.inference_mode is not None:
        runtime_state.inference_mode = payload.inference_mode
        changes["inference_mode"] = payload.inference_mode
    if payload.offline_only_mode is not None:
        runtime_state.offline_only_mode = payload.offline_only_mode
        changes["offline_only_mode"] = payload.offline_only_mode
    if payload.data_retention_days is not None:
        runtime_state.data_retention_days = payload.data_retention_days
        changes["data_retention_days"] = payload.data_retention_days

    # Sync live pipeline engine if already loaded
    try:
        from backend.ai.pipeline import get_pipeline
        p = get_pipeline()
        if p.engine is not None:
            p.engine.threshold = settings.RECOGNITION_THRESHOLD
            p.engine.snn_weight = settings.SNN_WEIGHT
            p.engine.cosine_weight = settings.COSINE_WEIGHT
            p.engine.mode = runtime_state.inference_mode
        p.quality_assessor.min_face_size = settings.MIN_FACE_SIZE
    except Exception:
        pass

    db.add(AuditLog(
        organization_id=user["org_id"],
        actor_email=user["sub"],
        actor_role=user["role"],
        action="update_settings",
        resource_type="system_settings",
        resource_id="runtime",
        details_json=json.dumps(changes),
    ))
    db.commit()

    return await get_system_settings(user=user)

