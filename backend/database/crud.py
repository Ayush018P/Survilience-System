"""
NeuroGuard AI - Database CRUD Operations
=========================================
Complete Create, Read, Update, Delete operations for all models.
"""

import datetime
import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy import func, desc
from sqlalchemy.orm import Session

from backend.database.models import Embedding, Event, ModelRecord, Subject, Organization, AppUser, Camera

logger = logging.getLogger(__name__)

# =============================================================================
# Organization & AppUser (SaaS)
# =============================================================================

def get_app_user_by_email(db: Session, email: str) -> Optional[AppUser]:
    return db.query(AppUser).filter(AppUser.email == email).first()

def create_organization_and_user(db: Session, email: str, name: str, picture: Optional[str] = None, password_hash: Optional[str] = None) -> AppUser:
    org_name = f"{name.split()[0]}'s Organization" if name else "My Organization"
    org = Organization(name=org_name)
    db.add(org)
    db.commit()
    db.refresh(org)
    
    app_user = AppUser(
        email=email,
        name=name,
        picture=picture,
        password_hash=password_hash,
        role="org_owner",
        organization_id=org.id
    )
    db.add(app_user)
    db.commit()
    db.refresh(app_user)
    return app_user

# =============================================================================
# Cameras CRUD
# =============================================================================

def create_camera(db: Session, organization_id: int, name: str, rtsp_url: str, location: Optional[str]) -> Camera:
    camera = Camera(organization_id=organization_id, name=name, rtsp_url=rtsp_url, location=location)
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera

def get_cameras(db: Session, organization_id: int) -> List[Camera]:
    return db.query(Camera).filter(Camera.organization_id == organization_id).all()

def delete_camera(db: Session, organization_id: int, camera_id: int) -> bool:
    camera = db.query(Camera).filter(Camera.organization_id == organization_id, Camera.id == camera_id).first()
    if not camera:
        return False
    db.delete(camera)
    db.commit()
    return True

# =============================================================================
# Subjects CRUD (Formerly Users)
# =============================================================================

def create_subject(
    db: Session,
    organization_id: int,
    name: str,
    employee_id: str,
    department: str,
    role: str = "employee",
    photo_path: Optional[str] = None,
    risk_level: int = 0,
    watchlist_reason: Optional[str] = None,
    zone_access_level: str = "public",
) -> Subject:
    subject = Subject(
        organization_id=organization_id,
        name=name,
        employee_id=employee_id,
        department=department,
        role=role,
        photo_path=photo_path,
        risk_level=risk_level,
        watchlist_reason=watchlist_reason,
        zone_access_level=zone_access_level,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    logger.info(f"Created subject: {subject.name} (ID: {subject.id})")
    return subject

def get_subject(db: Session, organization_id: int, subject_id: int) -> Optional[Subject]:
    return db.query(Subject).filter(Subject.organization_id == organization_id, Subject.id == subject_id).first()

def get_subject_by_employee_id(db: Session, organization_id: int, employee_id: str) -> Optional[Subject]:
    return db.query(Subject).filter(Subject.organization_id == organization_id, Subject.employee_id == employee_id).first()

def get_all_subjects(db: Session, organization_id: int, skip: int = 0, limit: int = 100) -> List[Subject]:
    return db.query(Subject).filter(Subject.organization_id == organization_id).order_by(desc(Subject.created_at)).offset(skip).limit(limit).all()

def search_subjects(db: Session, organization_id: int, query: str) -> List[Subject]:
    search_pattern = f"%{query}%"
    return (
        db.query(Subject)
        .filter(Subject.organization_id == organization_id)
        .filter(
            (Subject.name.ilike(search_pattern))
            | (Subject.employee_id.ilike(search_pattern))
            | (Subject.department.ilike(search_pattern))
        )
        .all()
    )

def update_subject(
    db: Session,
    organization_id: int,
    subject_id: int,
    name: Optional[str] = None,
    department: Optional[str] = None,
    role: Optional[str] = None,
    photo_path: Optional[str] = None,
    risk_level: Optional[int] = None,
    watchlist_reason: Optional[str] = None,
    zone_access_level: Optional[str] = None,
) -> Optional[Subject]:
    subject = get_subject(db, organization_id, subject_id)
    if subject is None:
        return None

    if name is not None:
        subject.name = name
    if department is not None:
        subject.department = department
    if role is not None:
        subject.role = role
    if photo_path is not None:
        subject.photo_path = photo_path
    if risk_level is not None:
        subject.risk_level = risk_level
    if watchlist_reason is not None:
        subject.watchlist_reason = watchlist_reason
    if zone_access_level is not None:
        subject.zone_access_level = zone_access_level

    db.commit()
    db.refresh(subject)
    return subject

def delete_subject(db: Session, organization_id: int, subject_id: int) -> bool:
    subject = get_subject(db, organization_id, subject_id)
    if subject is None:
        return False
    db.delete(subject)
    db.commit()
    return True

def count_subjects(db: Session, organization_id: int) -> int:
    return db.query(func.count(Subject.id)).filter(Subject.organization_id == organization_id).scalar() or 0

# =============================================================================
# Embeddings CRUD
# =============================================================================

def create_embedding(
    db: Session, organization_id: int, subject_id: int, vector: np.ndarray, is_centroid: bool = False
) -> Embedding:
    embedding = Embedding(organization_id=organization_id, subject_id=subject_id, vector=vector, is_centroid=int(is_centroid))
    db.add(embedding)
    db.commit()
    db.refresh(embedding)
    return embedding

def store_embeddings_batch(
    db: Session,
    organization_id: int,
    subject_id: int,
    vectors: np.ndarray,
    centroid: np.ndarray,
) -> List[Embedding]:
    embeddings = []
    for vector in vectors:
        emb = Embedding(organization_id=organization_id, subject_id=subject_id, vector=vector, is_centroid=0)
        embeddings.append(emb)
    centroid_emb = Embedding(organization_id=organization_id, subject_id=subject_id, vector=centroid, is_centroid=1)
    embeddings.append(centroid_emb)
    db.add_all(embeddings)
    db.commit()
    for emb in embeddings:
        db.refresh(emb)
    return embeddings

def get_subject_embeddings(db: Session, organization_id: int, subject_id: int) -> List[np.ndarray]:
    embeddings = db.query(Embedding).filter(Embedding.organization_id == organization_id, Embedding.subject_id == subject_id, Embedding.is_centroid == 0).all()
    return [np.array(emb.vector, dtype=np.float32) for emb in embeddings]

def get_subject_centroid(db: Session, organization_id: int, subject_id: int) -> Optional[np.ndarray]:
    centroid = db.query(Embedding).filter(Embedding.organization_id == organization_id, Embedding.subject_id == subject_id, Embedding.is_centroid == 1).first()
    if centroid is None:
        return None
    return np.array(centroid.vector, dtype=np.float32)

def get_all_centroids(db: Session, organization_id: int) -> Dict[int, Tuple[np.ndarray, str]]:
    results = (
        db.query(Embedding, Subject.name)
        .join(Subject, Embedding.subject_id == Subject.id)
        .filter(Embedding.organization_id == organization_id, Embedding.is_centroid == 1)
        .all()
    )
    centroids = {}
    for emb, subject_name in results:
        centroids[emb.subject_id] = (np.array(emb.vector, dtype=np.float32), subject_name)
    return centroids

def delete_subject_embeddings(db: Session, organization_id: int, subject_id: int) -> int:
    count = db.query(Embedding).filter(Embedding.organization_id == organization_id, Embedding.subject_id == subject_id).delete()
    db.commit()
    return count

def get_all_embeddings_with_labels(db: Session, organization_id: int) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    results = (
        db.query(Embedding, Subject.name)
        .join(Subject, Embedding.subject_id == Subject.id)
        .filter(Embedding.organization_id == organization_id, Embedding.is_centroid == 0)
        .all()
    )
    if not results:
        return np.array([]), np.array([]), []
    embeddings = []
    labels = []
    subject_names = {}
    for emb, subject_name in results:
        embeddings.append(np.array(emb.vector, dtype=np.float32))
        labels.append(emb.subject_id)
        subject_names[emb.subject_id] = subject_name
    return (
        np.array(embeddings),
        np.array(labels),
        [subject_names.get(uid, "Unknown") for uid in sorted(subject_names.keys())],
    )

# =============================================================================
# Events CRUD
# =============================================================================

def create_event(
    db: Session,
    organization_id: int,
    event_type: str,
    confidence: float,
    subject_id: Optional[int] = None,
    person_name: Optional[str] = None,
    snn_score: Optional[float] = None,
    cosine_score: Optional[float] = None,
    cnn_latency_ms: Optional[float] = None,
    snn_latency_ms: Optional[float] = None,
    hybrid_latency_ms: Optional[float] = None,
    cnn_macs: Optional[int] = None,
    snn_spikes_ac: Optional[int] = None,
    is_identity_switch: Optional[bool] = None,
    stability_score: Optional[float] = None,
    snapshot_path: Optional[str] = None,
    threat_level: str = "green",
    threat_type: str = "none",
    threat_confidence: float = 0.0,
    threat_persistence: int = 0,
    threat_score: int = 0,
) -> Event:
    event = Event(
        organization_id=organization_id,
        subject_id=subject_id,
        event_type=event_type,
        person_name=person_name,
        confidence=confidence,
        snn_score=snn_score,
        cosine_score=cosine_score,
        cnn_latency_ms=cnn_latency_ms,
        snn_latency_ms=snn_latency_ms,
        hybrid_latency_ms=hybrid_latency_ms,
        cnn_macs=cnn_macs,
        snn_spikes_ac=snn_spikes_ac,
        is_identity_switch=int(is_identity_switch) if is_identity_switch is not None else None,
        stability_score=stability_score,
        snapshot_path=snapshot_path,
        threat_level=threat_level,
        threat_type=threat_type,
        threat_confidence=threat_confidence,
        threat_persistence=threat_persistence,
        threat_score=threat_score,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event

def get_events(
    db: Session,
    organization_id: int,
    event_type: Optional[str] = None,
    start_date: Optional[datetime.datetime] = None,
    end_date: Optional[datetime.datetime] = None,
    skip: int = 0,
    limit: int = 100,
) -> List[Event]:
    query = db.query(Event).filter(Event.organization_id == organization_id)
    if event_type:
        query = query.filter(Event.event_type == event_type)
    if start_date:
        query = query.filter(Event.timestamp >= start_date)
    if end_date:
        query = query.filter(Event.timestamp <= end_date)
    return query.order_by(desc(Event.timestamp)).offset(skip).limit(limit).all()

def get_today_events(db: Session, organization_id: int) -> List[Event]:
    today_start = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.query(Event)
        .filter(Event.organization_id == organization_id)
        .filter(Event.timestamp >= today_start)
        .order_by(desc(Event.timestamp))
        .all()
    )

def count_events_by_type(
    db: Session,
    organization_id: int,
    event_type: str,
    start_date: Optional[datetime.datetime] = None,
) -> int:
    query = db.query(func.count(Event.id)).filter(Event.organization_id == organization_id, Event.event_type == event_type)
    if start_date:
        query = query.filter(Event.timestamp >= start_date)
    return query.scalar() or 0

def get_daily_event_counts(db: Session, organization_id: int, days: int = 7) -> List[Dict]:
    start_date = datetime.datetime.utcnow() - datetime.timedelta(days=days)
    events = (
        db.query(Event)
        .filter(Event.organization_id == organization_id)
        .filter(Event.timestamp >= start_date)
        .order_by(Event.timestamp)
        .all()
    )
    daily_counts: Dict[str, Dict[str, int]] = {}
    for event in events:
        day_key = event.timestamp.strftime("%Y-%m-%d")
        if day_key not in daily_counts:
            daily_counts[day_key] = {"recognized": 0, "stranger": 0}
        daily_counts[day_key][event.event_type] = daily_counts[day_key].get(event.event_type, 0) + 1
    return [{"date": date, **counts} for date, counts in sorted(daily_counts.items())]

def get_hourly_traffic(db: Session, organization_id: int) -> List[Dict]:
    today_start = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    events = (
        db.query(Event)
        .filter(Event.organization_id == organization_id)
        .filter(Event.timestamp >= today_start)
        .order_by(Event.timestamp)
        .all()
    )
    hourly: Dict[int, int] = {h: 0 for h in range(24)}
    for event in events:
        hourly[event.timestamp.hour] += 1
    return [{"hour": h, "count": c} for h, c in sorted(hourly.items())]

# =============================================================================
# Threat Analytics
# =============================================================================

def get_threat_analytics_summary(db: Session, organization_id: int, days: int = 7) -> Dict:
    start_date = datetime.datetime.utcnow() - datetime.timedelta(days=days)
    events = (
        db.query(Event)
        .filter(Event.organization_id == organization_id)
        .filter(Event.timestamp >= start_date)
        .filter(Event.threat_level != "green")
        .order_by(Event.timestamp)
        .all()
    )
    threats_by_type = {}
    daily_threats = {}
    total_score = 0
    today_count = 0
    today_start = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    for e in events:
        t_type = e.threat_type or "unknown"
        threats_by_type[t_type] = threats_by_type.get(t_type, 0) + 1
        day_key = e.timestamp.strftime("%Y-%m-%d")
        if day_key not in daily_threats:
            daily_threats[day_key] = {"date": day_key, "count": 0, "total_score": 0}
        daily_threats[day_key]["count"] += 1
        daily_threats[day_key]["total_score"] += e.threat_score
        total_score += e.threat_score
        if e.timestamp >= today_start:
            today_count += 1

    formatted_types = [{"threat_type": k, "count": v} for k, v in threats_by_type.items()]
    formatted_time = []
    for day_key, data in sorted(daily_threats.items()):
        avg_score = data["total_score"] / data["count"] if data["count"] > 0 else 0
        formatted_time.append({"date": day_key, "count": data["count"], "avg_score": round(avg_score, 2)})
        
    avg_total_score = total_score / len(events) if events else 0.0
    return {
        "average_threat_score": round(avg_total_score, 2),
        "high_threat_count_today": today_count,
        "threats_by_type": formatted_types,
        "threats_over_time": formatted_time
    }

def get_recent_high_threats(db: Session, organization_id: int, limit: int = 10) -> List[Event]:
    return (
        db.query(Event)
        .filter(Event.organization_id == organization_id)
        .filter(Event.threat_level != "green")
        .order_by(desc(Event.timestamp))
        .limit(limit)
        .all()
    )

# =============================================================================
# Model Records CRUD (Global across orgs for now, since models are global)
# =============================================================================

def create_model_record(
    db: Session,
    version: str,
    accuracy: float,
    num_classes: int,
    num_epochs: int,
    checkpoint_path: str,
    loss_final: Optional[float] = None,
    training_duration_seconds: Optional[float] = None,
    is_active: bool = False,
    notes: Optional[str] = None,
) -> ModelRecord:
    model = ModelRecord(
        version=version,
        accuracy=accuracy,
        num_classes=num_classes,
        num_epochs=num_epochs,
        checkpoint_path=checkpoint_path,
        loss_final=loss_final,
        training_duration_seconds=training_duration_seconds,
        is_active=int(is_active),
        notes=notes,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model

def get_model_record(db: Session, model_id: int) -> Optional[ModelRecord]:
    return db.query(ModelRecord).filter(ModelRecord.id == model_id).first()

def get_active_model(db: Session) -> Optional[ModelRecord]:
    return db.query(ModelRecord).filter(ModelRecord.is_active == 1).first()

def set_active_model(db: Session, model_id: int) -> Optional[ModelRecord]:
    db.query(ModelRecord).update({ModelRecord.is_active: 0})
    model = db.query(ModelRecord).filter(ModelRecord.id == model_id).first()
    if model:
        model.is_active = 1
        db.commit()
        db.refresh(model)
    return model

def get_all_models(db: Session) -> List[ModelRecord]:
    return db.query(ModelRecord).order_by(desc(ModelRecord.created_at)).all()

def delete_model_record(db: Session, model_id: int) -> bool:
    model = get_model_record(db, model_id)
    if model is None:
        return False
    db.delete(model)
    db.commit()
    return True
