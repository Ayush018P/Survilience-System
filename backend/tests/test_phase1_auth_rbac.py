"""
Phase 1 Integration Tests: Authentication, RBAC, Tenant Isolation,
JWT Security, Concurrency, and WebSocket Authentication.
"""

import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.database.models import Base, Camera, Organization, Subject
from backend.database.session import get_db
from backend.main import app
from backend.services.auth_service import create_access_token, verify_ws_token


@pytest.fixture()
def test_client():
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


def test_first_run_setup_and_concurrent_race(test_client):
    client, _ = test_client

    res = client.get("/api/auth/setup-status")
    assert res.status_code == 200
    assert res.json()["initialized"] is False

    # Concurrent first-run setup attempts: exactly one 201 and one 409
    def do_setup(idx: int):
        return client.post(
            "/api/auth/setup",
            json={
                "organization_name": f"Org {idx}",
                "name": f"Admin {idx}",
                "email": f"admin{idx}@acme.local",
                "password": "StrongPassword123",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(do_setup, [1, 2]))

    statuses = sorted([r.status_code for r in results])
    assert statuses == [201, 409]
    assert client.get("/api/auth/setup-status").json()["initialized"] is True


def test_jwt_validation_expired_tampered_and_unauthorized(test_client):
    client, SessionLocal = test_client

    setup = client.post(
        "/api/auth/setup",
        json={
            "organization_name": "Acme",
            "name": "Alice",
            "email": "alice@acme.local",
            "password": "StrongPassword123",
        },
    )
    assert setup.status_code == 201
    valid_token = setup.json()["access_token"]

    # Protected endpoints reject unauthenticated requests
    for path in ["/api/users", "/api/cameras", "/api/events", "/api/models", "/api/auth/me"]:
        assert client.get(path).status_code == 401

    # Expired token rejected
    expired_token = create_access_token(
        {"sub": "alice@acme.local", "org_id": 1, "role": "admin", "user_id": 1},
        expires_delta=timedelta(minutes=-5),
    )
    assert client.get("/api/users", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401

    # Tampered-signature token rejected
    tampered = jwt.encode(
        {"sub": "alice@acme.local", "org_id": 1, "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "wrong-secret",
        algorithm=settings.JWT_ALGORITHM,
    )
    assert client.get("/api/users", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401

    # Malformed token rejected
    assert client.get("/api/users", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    # WebSocket token verification
    with SessionLocal() as db:
        assert verify_ws_token(valid_token, db)["sub"] == "alice@acme.local"
        for bad_ws in [None, "", expired_token, tampered, "malformed"]:
            with pytest.raises(Exception):
                verify_ws_token(bad_ws, db)


def test_rbac_boundaries_and_tenant_isolation(test_client):
    client, SessionLocal = test_client

    admin_token = client.post(
        "/api/auth/setup",
        json={
            "organization_name": "Org One",
            "name": "Admin One",
            "email": "admin1@org1.local",
            "password": "Password123!",
        },
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create operator & viewer in Org 1
    for role, email in [("operator", "op1@org1.local"), ("viewer", "view1@org1.local")]:
        r = client.post(
            "/api/auth/users",
            headers=admin_headers,
            json={"name": role.title(), "email": email, "password": "Password123!", "role": role},
        )
        assert r.status_code == 201

    op_token = client.post("/api/auth/login", json={"email": "op1@org1.local", "password": "Password123!"}).json()["access_token"]
    view_token = client.post("/api/auth/login", json={"email": "view1@org1.local", "password": "Password123!"}).json()["access_token"]
    op_headers = {"Authorization": f"Bearer {op_token}"}
    view_headers = {"Authorization": f"Bearer {view_token}"}

    # Viewer permissions: read allowed, mutations forbidden
    assert client.get("/api/cameras", headers=view_headers).status_code == 200
    assert client.get("/api/events", headers=view_headers).status_code == 200
    assert client.post("/api/cameras", headers=view_headers, json={"name": "Cam", "rtsp_url": "rtsp://x"}).status_code == 403
    assert client.post("/api/train", headers=view_headers, json={"epochs": 10}).status_code == 403
    assert client.get("/api/auth/users", headers=view_headers).status_code == 403

    # Operator permissions: cannot manage cameras or auth users, can run benchmark/train
    assert client.post("/api/cameras", headers=op_headers, json={"name": "Cam", "rtsp_url": "rtsp://x"}).status_code == 403
    assert client.get("/api/auth/users", headers=op_headers).status_code == 403
    assert client.delete("/api/users/999", headers=op_headers).status_code == 403

    # Admin creates camera in Org 1
    assert client.post("/api/cameras", headers=admin_headers, json={"name": "Org1 Cam", "rtsp_url": "rtsp://1"}).status_code == 201

    # Seed Org 2 resources directly and verify Org 1 admin cannot access or delete them
    with SessionLocal() as db:
        org2 = Organization(name="Org Two")
        db.add(org2)
        db.commit()
        db.refresh(org2)

        cam2 = Camera(name="Org2 Cam", rtsp_url="rtsp://2", organization_id=org2.id)
        subj2 = Subject(name="Org2 Subject", employee_id="O2-1", department="Sec", organization_id=org2.id)
        db.add_all([cam2, subj2])
        db.commit()
        db.refresh(cam2)
        db.refresh(subj2)
        cam2_id, subj2_id = cam2.id, subj2.id

    org1_cams = client.get("/api/cameras", headers=admin_headers).json()
    assert all(c["name"] != "Org2 Cam" for c in org1_cams)
    assert client.delete(f"/api/cameras/{cam2_id}", headers=admin_headers).status_code == 404
    assert client.get(f"/api/users/{subj2_id}", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/users/{subj2_id}", headers=admin_headers).status_code == 404
