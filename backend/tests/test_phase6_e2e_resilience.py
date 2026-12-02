"""
Phase 6 End-to-End & Resilience Tests:
Verifies the complete operational workflow, settings secret minimization,
missing SNN checkpoint fallback, and Redis-offline resilience.
"""

import asyncio
import os
import tempfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.ai.hybrid_engine import HybridDecisionEngine
from backend.database.models import Base, Event
from backend.database.session import get_db
from backend.main import app
from backend.services.event_processor import process_security_event
from backend.services.redis_service import RedisService


@pytest.fixture()
def e2e_env():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal

    app.dependency_overrides.clear()
    engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def test_full_operational_workflow_e2e(e2e_env):
    client, SessionLocal = e2e_env

    # 1. Secure first-run admin setup
    setup = client.post(
        "/api/auth/setup",
        json={
            "organization_name": "Pilot Facility",
            "name": "Lead Admin",
            "email": "lead@pilot.local",
            "password": "PilotPassword123!",
        },
    )
    assert setup.status_code == 201
    headers = {"Authorization": f"Bearer {setup.json()['access_token']}"}

    # 2. Configure camera, zone, and restricted policy
    assert client.post("/api/cameras", headers=headers, json={"name": "Vault Cam", "rtsp_url": "rtsp://127.0.0.1/vault", "location": "Vault"}).status_code == 201
    assert client.post("/api/policies/zones", headers=headers, json={"name": "Data Vault", "access_level": "high_security"}).status_code == 201
    assert client.post(
        "/api/policies",
        headers=headers,
        json={
            "name": "Vault Strict Policy",
            "zone_name": "Data Vault",
            "required_access_level": "high_security",
            "allow_unidentified": False,
        },
    ).status_code == 201

    # 3. Simulate security event -> PolicyEngine creates Incident + PendingApproval
    with SessionLocal() as db:
        ev = Event(
            organization_id=1,
            subject_id=None,
            event_type="stranger",
            person_name="Unidentified",
            confidence=0.32,
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        _, inc = process_security_event(db, org_id=1, event=ev, zone_name="Data Vault")
        assert inc is not None
        inc_id = inc.id

    # 4. Run TriageAgent & AnalystAgent
    triage_res = client.post(f"/api/agents/triage/{inc_id}", headers=headers)
    assert triage_res.status_code == 200
    assert triage_res.json()["brief"]["incident_id"] == inc_id

    analyst_res = client.post(
        "/api/agents/analyst/query",
        headers=headers,
        json={"query": f"Check incident #{inc_id}", "use_llm": False},
    )
    assert analyst_res.status_code == 200
    assert str(inc_id) in analyst_res.json()["answer"]

    # 5. Human approval + Incident resolution
    approvals = client.get("/api/approvals?status=pending", headers=headers).json()
    assert len(approvals) >= 1
    assert client.post(f"/api/approvals/{approvals[0]['id']}/decide", headers=headers, json={"decision": "approved"}).status_code == 200
    assert client.post(f"/api/incidents/{inc_id}/review", headers=headers, json={"decision": "approved", "status": "resolved"}).status_code == 200

    # 6. Settings never leak secrets & updates persist
    s_res = client.get("/api/settings", headers=headers)
    assert s_res.status_code == 200
    assert "GROQ_API_KEY" not in s_res.text
    assert "JWT_SECRET" not in s_res.text
    upd = client.put("/api/settings", headers=headers, json={"offline_only_mode": True, "inference_mode": "cnn_baseline"})
    assert upd.status_code == 200
    assert upd.json()["offline_only_mode"] is True


def test_failure_resilience_missing_snn_and_redis_offline():
    # 1. Missing SNN model falls back cleanly to Cosine Similarity
    engine = HybridDecisionEngine(snn_model=None, idx_to_label={}, device="cpu", mode="adaptive_hybrid")
    vec = np.ones(512, dtype=np.float32)
    vec /= np.linalg.norm(vec)
    dec = engine.decide(vec, {1: (vec, "Test Subject")}, mode="adaptive_hybrid", use_temporal=False)
    assert dec.person_id == 1
    assert dec.snn_invoked is False

    # 2. Redis unavailable -> in-memory fallback works without raising
    async def _check_redis():
        rsvc = RedisService()
        await rsvc.cache_centroid("1:1", vec, "Test Subject")
        cached = await rsvc.get_all_cached_centroids()
        assert "1:1" in cached

    asyncio.run(_check_redis())
