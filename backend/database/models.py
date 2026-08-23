"""
NeuroGuard AI - Database ORM Models
====================================
SQLAlchemy models for SaaS Multi-Tenancy (Organizations, AppUsers)
and Surveillance Data (Subjects, Events, Embeddings, Cameras).
"""

import datetime
from typing import Optional

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    BigInteger,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship
from pgvector.sqlalchemy import Vector


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


class Organization(Base):
    """A tenant/company using the SaaS platform."""
    __tablename__ = "organizations"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    name: str = Column(String(100), nullable=False)
    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )

    app_users = relationship("AppUser", back_populates="organization", cascade="all, delete-orphan")
    cameras = relationship("Camera", back_populates="organization", cascade="all, delete-orphan")
    subjects = relationship("Subject", back_populates="organization", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="organization", cascade="all, delete-orphan")
    embeddings = relationship("Embedding", back_populates="organization", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Organization(id={self.id}, name='{self.name}')>"


class AppUser(Base):
    """A user logging into the SaaS dashboard (e.g., via Google)."""
    __tablename__ = "app_users"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    email: str = Column(String(255), unique=True, nullable=False, index=True)
    password_hash: Optional[str] = Column(String(255), nullable=True)
    name: str = Column(String(100), nullable=False)
    picture: Optional[str] = Column(String(500), nullable=True)
    role: str = Column(String(50), nullable=False, default="admin")  # org_owner, admin, viewer
    
    organization_id: int = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization = relationship("Organization", back_populates="app_users")

    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<AppUser(email='{self.email}', org_id={self.organization_id})>"


class Camera(Base):
    """An IP Camera (RTSP) registered to an organization."""
    __tablename__ = "cameras"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    name: str = Column(String(100), nullable=False)
    rtsp_url: str = Column(String(500), nullable=False)
    location: Optional[str] = Column(String(100), nullable=True)
    is_active: bool = Column(Integer, default=1, nullable=False)
    
    organization_id: int = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization = relationship("Organization", back_populates="cameras")

    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )


class Subject(Base):
    """Registered person in the surveillance system (Faces)."""
    __tablename__ = "subjects"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    name: str = Column(String(100), nullable=False, index=True)
    employee_id: str = Column(String(50), nullable=False, index=True) # Removed unique=True to allow same ID across orgs
    department: str = Column(String(100), nullable=False)
    role: str = Column(String(50), nullable=False, default="employee")
    photo_path: Optional[str] = Column(String(500), nullable=True)
    risk_level: int = Column(Integer, nullable=False, default=0)
    watchlist_reason: Optional[str] = Column(String(255), nullable=True)
    zone_access_level: str = Column(String(50), nullable=False, default="public")
    
    organization_id: int = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization = relationship("Organization", back_populates="subjects")

    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )

    # Relationships
    embeddings = relationship(
        "Embedding", back_populates="subject", cascade="all, delete-orphan"
    )
    events = relationship(
        "Event", back_populates="subject", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Subject(id={self.id}, name='{self.name}', org_id={self.organization_id})>"


class Embedding(Base):
    """Face embedding vectors for a registered subject."""
    __tablename__ = "embeddings"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    subject_id: int = Column(
        Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    
    organization_id: int = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization = relationship("Organization", back_populates="embeddings")
    
    vector = Column(Vector(512), nullable=False)  # pgvector handles numpy arrays
    is_centroid: bool = Column(Integer, default=0, nullable=False)  # SQLite bool
    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )

    # Relationships
    subject = relationship("Subject", back_populates="embeddings")

    def __repr__(self) -> str:
        return f"<Embedding(id={self.id}, subject_id={self.subject_id})>"


class Event(Base):
    """Recognition and stranger detection events."""
    __tablename__ = "events"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    subject_id: Optional[int] = Column(
        Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    
    organization_id: int = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization = relationship("Organization", back_populates="events")

    event_type: str = Column(
        String(20), nullable=False, index=True
    )  # "recognized" | "stranger"
    person_name: Optional[str] = Column(String(100), nullable=True)
    confidence: float = Column(Float, nullable=False, default=0.0)
    snn_score: Optional[float] = Column(Float, nullable=True)
    cosine_score: Optional[float] = Column(Float, nullable=True)
    cnn_latency_ms: Optional[float] = Column(Float, nullable=True)
    snn_latency_ms: Optional[float] = Column(Float, nullable=True)
    hybrid_latency_ms: Optional[float] = Column(Float, nullable=True)
    cnn_macs: Optional[int] = Column(BigInteger, nullable=True)
    snn_spikes_ac: Optional[int] = Column(BigInteger, nullable=True)
    is_identity_switch: Optional[bool] = Column(Integer, nullable=True)
    stability_score: Optional[float] = Column(Float, nullable=True)
    snapshot_path: Optional[str] = Column(String(500), nullable=True)
    video_path: Optional[str] = Column(String(500), nullable=True)
    threat_level: str = Column(String(20), nullable=False, default="green")
    threat_type: str = Column(String(50), nullable=False, default="none")
    threat_confidence: float = Column(Float, nullable=False, default=0.0)
    threat_persistence: int = Column(Integer, nullable=False, default=0)
    threat_score: int = Column(Integer, nullable=False, default=0)
    timestamp: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False, index=True
    )

    # Relationships
    subject = relationship("Subject", back_populates="events")

    def __repr__(self) -> str:
        return (
            f"<Event(id={self.id}, org_id={self.organization_id}, type='{self.event_type}')>"
        )


class ModelRecord(Base):
    """Trained SNN model metadata and checkpoints."""
    __tablename__ = "models"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    version: str = Column(String(50), nullable=False, unique=True)
    accuracy: float = Column(Float, nullable=False, default=0.0)
    num_classes: int = Column(Integer, nullable=False, default=0)
    num_epochs: int = Column(Integer, nullable=False, default=0)
    loss_final: float = Column(Float, nullable=True)
    checkpoint_path: str = Column(String(500), nullable=False)
    training_duration_seconds: float = Column(Float, nullable=True)
    is_active: bool = Column(Integer, default=0, nullable=False)  # SQLite bool
    notes: Optional[str] = Column(Text, nullable=True)
    created_at: datetime.datetime = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )
