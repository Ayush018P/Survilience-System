"""
NeuroGuard AI - Model Lifecycle & Benchmarking API
==================================================
Provides model version listing, activation/rollback, and reproducible
CNN vs. SNN vs. Static Hybrid vs. Adaptive Hybrid benchmarking.
"""

import logging
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.session import get_db
from backend.schemas.schemas import ModelListResponse, ModelResponse
from backend.services.auth_service import require_admin, require_operator, require_viewer
from backend.services.benchmark_service import benchmark_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models", tags=["Models & Benchmarks"])


@router.get("", response_model=ModelListResponse)
async def list_models(
    db: Session = Depends(get_db),
    user: dict = Depends(require_viewer),
):
    """List all registered SNN model checkpoints."""
    records = crud.get_all_models(db)
    return ModelListResponse(models=[ModelResponse.model_validate(r) for r in records])


@router.post("/{model_id}/activate", response_model=ModelResponse)
async def activate_model(
    model_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    """Activate or rollback to a specific SNN model checkpoint."""
    record = crud.set_active_model(db, model_id)
    if not record:
        raise HTTPException(status_code=404, detail="Model record not found")
    if not os.path.exists(record.checkpoint_path):
        raise HTTPException(status_code=400, detail="Model checkpoint file missing on disk")
    return ModelResponse.model_validate(record)


@router.post("/benchmark")
async def run_recognition_benchmark(
    dataset_scope: str = "mixed_preliminary",
    use_multi_template: bool = True,
    fusion_strategy: str = "uncertainty_aware",
    include_snn_ablation: bool = False,
    db: Session = Depends(get_db),
    user: dict = Depends(require_operator),
):
    """Execute reproducible benchmark comparing CNN, SNN, MLP ablation, Static Hybrid, and Adaptive Hybrid."""
    org_id = user.get("org_id", 1)
    try:
        return benchmark_service.run_benchmark(
            db,
            org_id=org_id,
            dataset_scope=dataset_scope,
            use_multi_template=use_multi_template,
            fusion_strategy=fusion_strategy,
            include_snn_ablation=include_snn_ablation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/benchmark/latest")
async def get_latest_benchmark(
    user: dict = Depends(require_viewer),
):
    """Retrieve the latest saved benchmark report for this organization."""
    org_id = user.get("org_id", 1)
    report = benchmark_service.get_latest_benchmark(org_id=org_id)
    if not report:
        return {"available": False, "report": None}
    return {"available": True, "report": report}

