"""
NeuroGuard AI - Analytics API
==============================
System performance and recognition statistics scoped by organization.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.session import get_db
from backend.schemas.schemas import AnalyticsResponse, SystemMetrics, ThreatAnalyticsResponse
from backend.services.auth_service import get_current_user
from backend.services.redis_service import redis_service

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("", response_model=AnalyticsResponse)
async def get_analytics(
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    sys_metrics = SystemMetrics()
    if redis_service.is_connected:
        cached_metrics = await redis_service.get_metrics()
        if cached_metrics:
            sys_metrics = SystemMetrics(**cached_metrics)

    total_subjects = crud.count_subjects(db, org_id)
    
    recognized = crud.count_events_by_type(db, org_id, "recognized")
    strangers = crud.count_events_by_type(db, org_id, "stranger")
    
    total_events = recognized + strangers
    
    # Accuracy from active model (Global)
    active_model = crud.get_active_model(db)
    accuracy = active_model.accuracy * 100 if active_model else 0.0

    daily_counts = crud.get_daily_event_counts(db, org_id, days=7)
    hourly_traffic = crud.get_hourly_traffic(db, org_id)

    return AnalyticsResponse(
        system_metrics=sys_metrics,
        total_subjects=total_subjects,
        total_events=total_events,
        total_recognized=recognized,
        total_strangers=strangers,
        recognition_accuracy=accuracy,
        daily_counts=daily_counts,
        hourly_traffic=hourly_traffic,
    )


@router.get("/threats", response_model=ThreatAnalyticsResponse)
async def get_threat_analytics(
    days: int = 7,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    summary = crud.get_threat_analytics_summary(db, org_id, days=days)
    recent = crud.get_recent_high_threats(db, org_id, limit=10)
    
    return ThreatAnalyticsResponse(
        average_threat_score=summary["average_threat_score"],
        high_threat_count_today=summary["high_threat_count_today"],
        threats_by_type=summary["threats_by_type"],
        threats_over_time=summary["threats_over_time"],
        recent_high_threats=recent,
    )
