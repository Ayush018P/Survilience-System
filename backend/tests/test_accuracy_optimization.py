"""
Accuracy Optimization & Open-Set Verification Tests:
- Validates SignedOnOffEncoder, RateSpikeEncoder, LatencySpikeEncoder
- Validates Multi-Template CNN & Agreement/Uncertainty-Aware fusion
- Validates real_only insufficient-data guard
- Evaluates a controlled 15-subject + 10-unknown pilot simulation (512-d clustered embeddings)
"""

import numpy as np
import pytest
import torch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.ai.hybrid_engine import HybridDecisionEngine
from backend.ai.snn_model import SurveillanceSNN
from backend.ai.spike_encoding import LatencySpikeEncoder, RateSpikeEncoder, SignedOnOffEncoder
from backend.database.models import Base, Embedding, Organization, Subject
from backend.services.benchmark_service import BenchmarkService


def test_encoders_preserve_sign_and_shapes():
    torch.manual_seed(42)
    vec = np.zeros(512, dtype=np.float32)
    vec[0] = 0.25
    vec[1] = -0.25

    signed = SignedOnOffEncoder(num_steps=20, device="cpu")
    s_spikes = signed.encode(vec)
    assert s_spikes.shape == (20, 1024)
    # Positive dim fires on ON channel [0], silent on OFF channel [512]
    assert s_spikes[:, 0].sum() > 0
    assert s_spikes[:, 512].sum() == 0
    # Negative dim fires on OFF channel [513], silent on ON channel [1]
    assert s_spikes[:, 1].sum() == 0
    assert s_spikes[:, 513].sum() > 0

    rate = RateSpikeEncoder(num_steps=20, device="cpu")
    assert rate.encode(vec).shape == (20, 512)

    lat = LatencySpikeEncoder(num_steps=20, device="cpu")
    assert lat.encode(vec).shape == (20, 512)


def test_multi_template_and_agreement_fusion():
    rng = np.random.default_rng(7)
    c1 = rng.standard_normal(512).astype(np.float32)
    c1 /= np.linalg.norm(c1)
    c2 = rng.standard_normal(512).astype(np.float32)
    c2 /= np.linalg.norm(c2)

    # Pose-shifted template for Subject 1
    pose_t = c1 + 0.15 * c2
    pose_t /= np.linalg.norm(pose_t)

    snn = SurveillanceSNN(num_classes=2)
    # Force SNN to always predict class 1 (Subject 2) to test disagreement handling
    with torch.no_grad():
        snn.fc3.bias[0] = -10.0
        snn.fc3.bias[1] = 10.0

    eng = HybridDecisionEngine(
        snn_model=snn,
        idx_to_label={0: 1, 1: 2},
        device="cpu",
        mode="static_hybrid",
        fusion_strategy="agreement_based",
    )
    centroids = {1: (c1, "Alice"), 2: (c2, "Bob")}
    templates = {1: [c1, pose_t], 2: [c2]}

    # Agreement-based fusion must return 'uncertain' when CNN (Alice) and SNN (Bob) disagree
    dec = eng.decide(pose_t, centroids, mode="static_hybrid", use_temporal=False, templates=templates)
    assert dec.outcome == "uncertain"
    assert dec.is_stranger is True
    assert dec.person_id is None


def test_real_only_insufficient_data_guard():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        org = Organization(name="Test Org")
        db.add(org)
        db.commit()
        db.refresh(org)

        # Seed only legacy EMP1001..EMP1004 subjects
        rng = np.random.default_rng(1)
        for idx in range(1, 5):
            s = Subject(name=f"Emp {idx}", employee_id=f"EMP100{idx}", department="Test", organization_id=org.id)
            db.add(s)
            db.commit()
            db.refresh(s)
            v = rng.standard_normal(512).astype(np.float32)
            v /= np.linalg.norm(v)
            db.add(Embedding(subject_id=s.id, organization_id=org.id, vector=v, is_centroid=0))
            db.add(Embedding(subject_id=s.id, organization_id=org.id, vector=v, is_centroid=0))
            db.add(Embedding(subject_id=s.id, organization_id=org.id, vector=v, is_centroid=1))
            db.commit()

        svc = BenchmarkService()
        with pytest.raises(ValueError, match="Insufficient real enrolled subjects"):
            svc.run_benchmark(db, org_id=org.id, dataset_scope="real_only")


def test_controlled_15_subject_accuracy_targets():
    """
    Controlled evaluation on 15 orthogonal-base subjects (8 train, 3 held-out test each = 45 test)
    plus 10 independent unknown subjects (30 unknown probes).
    """
    rng = np.random.default_rng(42)
    X_train, y_train, X_test, y_test = [], [], [], []
    train_centroids = {}
    train_templates = {}

    for sid in range(1, 16):
        base = rng.standard_normal(512).astype(np.float32)
        base /= np.linalg.norm(base)
        t_vecs = []
        for _ in range(8):
            v = base + rng.normal(0, 0.025, 512).astype(np.float32)
            v /= np.linalg.norm(v)
            X_train.append(v)
            y_train.append(sid)
            t_vecs.append(v)
        train_templates[sid] = t_vecs
        centroid = np.mean(np.stack(t_vecs), axis=0)
        centroid /= np.linalg.norm(centroid)
        train_centroids[sid] = (centroid.astype(np.float32), f"Subject-{sid}")

        for _ in range(3):
            vt = base + rng.normal(0, 0.025, 512).astype(np.float32)
            vt /= np.linalg.norm(vt)
            X_test.append(vt)
            y_test.append(sid)

    unknown_probes = []
    for _ in range(10):
        u_base = rng.standard_normal(512).astype(np.float32)
        u_base /= np.linalg.norm(u_base)
        for _ in range(3):
            uv = u_base + rng.normal(0, 0.02, 512).astype(np.float32)
            uv /= np.linalg.norm(uv)
            unknown_probes.append(uv)

    svc = BenchmarkService()
    report = svc.evaluate_arrays(
        X_train_arr=np.array(X_train, dtype=np.float32),
        y_train_arr=np.array(y_train, dtype=np.int64),
        X_test_arr=np.array(X_test, dtype=np.float32),
        y_test_arr=np.array(y_test, dtype=np.int64),
        train_centroids=train_centroids,
        unknown_probes=unknown_probes,
        train_templates=train_templates,
        seed=42,
        warmup_runs=2,
        latency_repeats=2,
        use_multi_template=True,
        fusion_strategy="uncertainty_aware",
        snn_encoding="signed_poisson",
        snn_steps=30,
    )

    modes = report["modes"]
    assert modes["cnn_baseline"]["accuracy"] >= 0.95
    assert modes["cnn_baseline"]["fpir"] < 0.05
    assert modes["cnn_baseline"]["fnir"] < 0.08
    assert modes["snn_only"]["accuracy"] >= 0.92
    assert modes["snn_only"]["f1_macro"] >= 0.90
    assert modes["static_hybrid"]["accuracy"] >= 0.92
    assert modes["adaptive_hybrid"]["accuracy"] >= 0.92
    assert modes["adaptive_hybrid"]["fpir"] < 0.05
    assert modes["adaptive_hybrid"]["avg_latency_ms"] < modes["static_hybrid"]["avg_latency_ms"]


def test_difficult_samples_trigger_adaptive_snn_and_real_only_sessions():
    """
    1. Verify adaptive_hybrid invokes SNN on difficult/ambiguous/borderline-quality samples.
    2. Verify real_only benchmark workflow executes end-to-end across independent capture sessions.
    """
    rng = np.random.default_rng(123)
    c1 = rng.standard_normal(512).astype(np.float32)
    c1 /= np.linalg.norm(c1)
    c2 = rng.standard_normal(512).astype(np.float32)
    c2 /= np.linalg.norm(c2)

    snn = SurveillanceSNN(num_classes=2)
    eng = HybridDecisionEngine(snn_model=snn, idx_to_label={0: 1, 1: 2}, device="cpu", mode="adaptive_hybrid")
    centroids = {1: (c1, "Alice"), 2: (c2, "Bob")}

    # Ambiguous midpoint probe -> narrow margin & moderate confidence -> SNN MUST be invoked
    ambiguous = (c1 + c2) / np.linalg.norm(c1 + c2)
    dec_ambig = eng.decide(ambiguous, centroids, mode="adaptive_hybrid", quality_score=0.85, use_temporal=False)
    assert dec_ambig.snn_invoked is True

    # Borderline quality (0.35 < 0.45) -> SNN MUST be invoked even on c1
    dec_qual = eng.decide(c1, centroids, mode="adaptive_hybrid", quality_score=0.35, use_temporal=False)
    assert dec_qual.snn_invoked is True

    # Real-only multi-session DB workflow
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        org = Organization(name="Real Pilot Org")
        db.add(org)
        db.commit()
        db.refresh(org)

        for idx in range(1, 5):
            subj = Subject(name=f"Real User {idx}", employee_id=f"REAL-{idx}", department="Eng", organization_id=org.id)
            db.add(subj)
            db.commit()
            db.refresh(subj)

            base = rng.standard_normal(512).astype(np.float32)
            base /= np.linalg.norm(base)
            for sess in ["session_1", "session_2"]:
                for _ in range(2):
                    v = base + rng.normal(0, 0.02, 512).astype(np.float32)
                    v /= np.linalg.norm(v)
                    db.add(Embedding(subject_id=subj.id, organization_id=org.id, vector=v, is_centroid=0, session_id=sess))
            db.add(Embedding(subject_id=subj.id, organization_id=org.id, vector=base, is_centroid=1, session_id="session_1"))
            db.commit()

        svc = BenchmarkService()
        report = svc.run_benchmark(db, org_id=org.id, dataset_scope="real_only", warmup_runs=1, latency_repeats=1)
        assert report["dataset_scope"] == "real_only"
        assert set(report["dataset_composition"]["capture_sessions"]) == {"session_1", "session_2"}
        assert report["modes"]["cnn_baseline"]["accuracy"] == 1.0

