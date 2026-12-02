"""
NeuroGuard AI - Surveillance API
=================================
WebSocket endpoint for real-time video surveillance processing.
"""

import asyncio
import base64
import json
import logging
import time
from typing import Dict

import cv2
import numpy as np
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from backend.database.session import SessionLocal
from backend.services.auth_service import verify_ws_token
from backend.services.redis_service import redis_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["Surveillance"])

# Active connections for cleanup
active_connections: Dict[WebSocket, dict] = {}


async def _verify_ws_token(token: str = None) -> dict:
    """Validate WebSocket JWT token against the database."""
    with SessionLocal() as db:
        return verify_ws_token(token, db)


@router.websocket("/surveillance")
async def surveillance_ws(websocket: WebSocket, token: str = None, camera_id: int = None):
    """
    WebSocket endpoint for real-time surveillance.
    Supports both local Webcam frames (base64) and remote RTSP streams (background processing).
    """
    await websocket.accept()
    
    try:
        user = await _verify_ws_token(token)
        from collections import deque
        conn_state = {
            "user": user,
            "frame_buffer": deque(maxlen=50),
            "is_recording": False,
            "recording_event_id": None,
            "recording_frames": [],
            "post_frames_collected": 0,
            "target_post_frames": 50
        }
        active_connections[websocket] = conn_state
        logger.info(f"Surveillance WebSocket connected: {user['sub']}, camera_id: {camera_id}")
    except Exception as e:
        logger.warning(f"WebSocket auth failed: {e}")
        await websocket.send_json({"error": str(e)})
        await websocket.close(code=1008)
        return

    try:
        from backend.ai.pipeline import get_pipeline
        pipeline = get_pipeline()
    except ImportError:
        logger.warning("AI Pipeline not ready yet. Running in mock mode.")
        pipeline = None
        
    rtsp_task = None
    org_id = user.get("org_id")
    
    # If a specific camera is selected, spawn a background task to process the RTSP stream
    if camera_id:
        from backend.database.session import SessionLocal
        from backend.database import crud
        
        with SessionLocal() as db:
            camera = db.query(crud.Camera).filter(crud.Camera.organization_id == org_id, crud.Camera.id == camera_id).first()
            if not camera:
                await websocket.send_json({"error": "Camera not found"})
                await websocket.close(code=1008)
                return
            rtsp_url = camera.rtsp_url
            
        async def rtsp_processor():
            cap = cv2.VideoCapture(rtsp_url)
            frame_id = 0
            try:
                while True:
                    ret, frame = cap.read()
                    if not ret:
                        await asyncio.sleep(0.1) # Reconnect logic could go here
                        continue
                        
                    start_time = time.time()
                    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    
                    results = []
                    threats = []
                    if pipeline:
                        with SessionLocal() as db:
                            pipeline_results, pipeline_threats = await pipeline.process_frame_async(frame_rgb, db, org_id)
                            results = [res.model_dump() for res in pipeline_results]
                            threats = [t.model_dump() for t in pipeline_threats]
                            
                            # (DVR logic omitted for brevity in background worker, but could be added)
                            
                    process_time = (time.time() - start_time) * 1000
                    frame_id += 1
                    
                    response = {
                        "results": results,
                        "threats": threats,
                        "frame_id": frame_id,
                        "processing_time_ms": round(process_time, 2),
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "rtsp_frame": True # Flag to let UI know it's a backend frame
                    }
                    
                    try:
                        await websocket.send_json(response)
                    except Exception:
                        break # WebSocket closed
                        
                    await asyncio.sleep(0.01) # Yield to event loop
            finally:
                cap.release()
                
        rtsp_task = asyncio.create_task(rtsp_processor())

    try:
        while True:
            # 1. Receive JSON message with frame data
            data = await websocket.receive_json()
            
            # If we are processing RTSP, we just ignore incoming frames, but we need to receive to handle disconnects
            if camera_id:
                continue
                
            if "frame" not in data:
                continue
                
            frame_id = data.get("frame_id", 0)
            base64_img = data["frame"]
            
            if "," in base64_img:
                base64_img = base64_img.split(",")[1]
                
            start_time = time.time()
            img_bytes = base64.b64decode(base64_img)
            enhance_low_light = data.get("enhance_low_light", False)
            inference_mode = data.get("inference_mode")
            zone_name = data.get("zone_name", "Main Lobby")
            
            def _decode_and_enhance(img_bytes_local, enhance):
                nparr = np.frombuffer(img_bytes_local, np.uint8)
                frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                if frame is None:
                    return None
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                if enhance:
                    lab = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2LAB)
                    l, a, b = cv2.split(lab)
                    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
                    cl = clahe.apply(l)
                    limg = cv2.merge((cl, a, b))
                    frame_rgb = cv2.cvtColor(limg, cv2.COLOR_LAB2RGB)
                return frame_rgb
                
            frame_rgb = await asyncio.to_thread(_decode_and_enhance, img_bytes, enhance_low_light)
            
            if frame_rgb is None:
                await websocket.send_json({"error": "Invalid frame data", "frame_id": frame_id})
                continue
            
            # 3. Process through AI Pipeline
            results = []
            threats = []
            if pipeline:
                from backend.database.session import SessionLocal
                with SessionLocal() as db:
                    pipeline_results, pipeline_threats = await pipeline.process_frame_async(
                        frame_rgb, db, org_id, inference_mode=inference_mode, zone_name=zone_name
                    )
                    results = [res.model_dump() for res in pipeline_results]
                    threats = [t.model_dump() for t in pipeline_threats]
                    
                    # DVR Logic
                    from backend.services.dvr_service import dvr_service
                    
                    conn_state["frame_buffer"].append(frame_rgb)
                    has_threat = any(r.threat_level != 'green' for r in pipeline_results)
                    
                    if has_threat and not conn_state["is_recording"]:
                        threat_events = [r.event_id for r in pipeline_results if r.threat_level != 'green' and r.event_id]
                        if threat_events:
                            conn_state["is_recording"] = True
                            conn_state["recording_event_id"] = threat_events[0]
                            conn_state["recording_frames"] = list(conn_state["frame_buffer"])
                            conn_state["post_frames_collected"] = 0
                    
                    elif conn_state["is_recording"]:
                        conn_state["recording_frames"].append(frame_rgb)
                        conn_state["post_frames_collected"] += 1
                        
                        if conn_state["post_frames_collected"] >= conn_state["target_post_frames"]:
                            asyncio.create_task(
                                dvr_service.compile_and_save_dvr(
                                    conn_state["recording_event_id"], 
                                    conn_state["recording_frames"]
                                )
                            )
                            conn_state["is_recording"] = False
                            conn_state["recording_frames"] = []
                            
            else:
                await asyncio.sleep(0.05)
            
            process_time = (time.time() - start_time) * 1000
            
            # 4. Send results back to client
            response = {
                "results": results,
                "threats": threats,
                "frame_id": frame_id,
                "processing_time_ms": round(process_time, 2),
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }
            
            await websocket.send_json(response)
            
            if redis_service.is_connected and frame_id % 10 == 0:
                import psutil
                await redis_service.update_metrics({
                    "fps": round(1000 / max(process_time, 1), 1),
                    "latency_ms": round(process_time, 2),
                    "cpu_percent": psutil.cpu_percent(),
                    "memory_percent": psutil.virtual_memory().percent
                })

    except WebSocketDisconnect:
        logger.info(f"Surveillance WebSocket disconnected: {active_connections.get(websocket, {}).get('sub')}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        if rtsp_task:
            rtsp_task.cancel()
        if websocket in active_connections:
            del active_connections[websocket]
