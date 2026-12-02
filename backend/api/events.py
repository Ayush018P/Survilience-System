"""
NeuroGuard AI - Events API
===========================
REST endpoints for event queries and exports, plus WebSocket for live alerts.
"""

import csv
import io
import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.session import get_db
from backend.schemas.schemas import EventListResponse, EventResponse
from backend.services.auth_service import get_current_user
from backend.services.redis_service import redis_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/events", tags=["Events"])


@router.get("", response_model=EventListResponse)
async def list_events(
    event_type: Optional[str] = Query(None, description="recognized or stranger"),
    days: int = Query(7, description="Number of days to look back"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    start_date = datetime.utcnow() - timedelta(days=days)
    
    events = crud.get_events(
        db, 
        organization_id=org_id,
        event_type=event_type, 
        start_date=start_date, 
        skip=skip, 
        limit=limit
    )
    
    if event_type:
        total = crud.count_events_by_type(db, org_id, event_type, start_date)
    else:
        total = crud.count_events_by_type(db, org_id, "recognized", start_date) + crud.count_events_by_type(db, org_id, "stranger", start_date)

    return EventListResponse(
        events=[EventResponse.model_validate(e) for e in events],
        total=total
    )


@router.get("/export")
async def export_events_csv(
    days: int = Query(30, description="Number of days to export"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    start_date = datetime.utcnow() - timedelta(days=days)
    events = crud.get_events(db, organization_id=org_id, start_date=start_date, limit=10000)
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        "ID", "Timestamp", "Type", "Person Name", "Confidence", 
        "SNN Score", "Cosine Score", "Snapshot Path"
    ])
    
    for e in events:
        writer.writerow([
            e.id,
            e.timestamp.isoformat(),
            e.event_type,
            e.person_name or "N/A",
            f"{e.confidence:.4f}",
            f"{e.snn_score:.4f}" if e.snn_score else "N/A",
            f"{e.cosine_score:.4f}" if e.cosine_score else "N/A",
            e.snapshot_path or ""
        ])
        
    output.seek(0)
    timestamp_str = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"neuroguard_events_{timestamp_str}.csv"
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/{event_id}/report")
async def download_incident_report(
    event_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    from backend.services.reporting_service import reporting_service
    from fastapi.responses import FileResponse
    from fastapi import HTTPException, status
    
    event = db.query(crud.Event).filter(crud.Event.organization_id == org_id, crud.Event.id == event_id).first()
    
    if not event:
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
        
    try:
        pdf_path = reporting_service.generate_incident_report(event)
        filename = pdf_path.split("/")[-1] if "/" in pdf_path else pdf_path.split("\\")[-1]
        
        return FileResponse(
            path=pdf_path,
            filename=filename,
            media_type="application/pdf"
        )
    except Exception as e:
        logger.error(f"Failed to generate report: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate incident report PDF.")

@router.get("/{event_id}/video")
async def stream_incident_video(
    event_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    org_id = user.get("org_id")
    import os
    from fastapi.responses import FileResponse
    from fastapi import HTTPException, status
    
    event = db.query(crud.Event).filter(crud.Event.organization_id == org_id, crud.Event.id == event_id).first()
    
    if not event or not event.video_path or not os.path.exists(event.video_path):
        raise HTTPException(status_code=404, detail="Video not found for this event")
        
    return FileResponse(path=event.video_path, media_type="video/mp4")

@router.websocket("/ws")
async def live_events_ws(websocket: WebSocket, token: str = None):
    await websocket.accept()

    from backend.database.session import SessionLocal
    from backend.services.auth_service import verify_ws_token
    try:
        with SessionLocal() as db:
            user = verify_ws_token(token, db)
    except Exception as e:
        await websocket.send_json({"error": f"Authentication failed: {e}"})
        await websocket.close(code=1008)
        return

    if not redis_service.is_connected:
        await websocket.send_json({"error": "Redis unavailable. Real-time events disabled."})
        while True:
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
        return

    try:
        async for event_data in redis_service.subscribe_events():
            if event_data.get("organization_id") == user.get("org_id"):
                await websocket.send_json(event_data)

    except WebSocketDisconnect:
        logger.info(f"Live events WebSocket disconnected for {user['sub']}")
    except Exception as e:
        logger.error(f"Live events WebSocket error: {e}")
