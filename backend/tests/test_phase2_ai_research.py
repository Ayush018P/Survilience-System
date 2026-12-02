"""
Phase 2 Tests: Image Quality Assessment, Poisson SNN, 4-Mode Adaptive Hybrid Engine,
and Reproducible Benchmarking Service.
"""

import numpy as np
import torch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.ai.hybrid_engine import HybridDecisionEngine
from backend.ai.quality import FaceQualityAssessor
from backend.ai.snn_model import SurveillanceSNN
from backend.ai.spike_encoding import PoissonSpikeEncoder
from backend.database.models import Base, Embedding, Organization, Subject
from backend.services.benchmark_service import BenchmarkService


def _unit_vec(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(512).astype(np.float32)
    return v / np.linalg.norm(v)


def test_face_quality_assessor_and_selective_clahe():
    assessor = FaceQualityAssessor(min_face_size=40, min_blur_variance=30.0)

    # Small face rejected
    small_crop = np.full((24, 24, 3), 120, dtype=np.uint8)
    assert assessor.assess_face_crop(small_crop).is_acceptable is False

    # Flat/blurry crop rejected
    blurry = np.full((100, 100, 3), 120, dtype=np.uint8)
    report_blur = assessor.assess_face_crop(blurry)
    assert report_blur.is_acceptable is False
    assert "motion_blur" in report_blur.rejection_reason

    # Sharp checkerboard crop accepted
    sharp = np.zeros((100, 100, 3), dtype=np.uint8)
    sharp[::2, ::2] = 200
    sharp[1::2, 1::2] = 60
    report_sharp = assessor.assess_face_crop(sharp)
    assert report_sharp.is_acceptable is True
    assert report_sharp.quality_score > 0.4

    # Selective CLAHE: bright frame untouched, dark frame enhanced
    bright = np.full((64, 64, 3), 140, dtype=np.uint8)
    _, applied_bright = assessor.selective_enhance_low_light(bright)
    assert applied_bright is False

    dark = np.full((64, 64, 3), 30, dtype=np.uint8)
    _, applied_dark = assessor.selective_enhance_low_light(dark)
    assert applied_dark is True


def test_poisson_snn_shapes_and_4_mode_adaptive_engine():
    torch.manual_seed(42)
    encoder = PoissonSpikeEncoder(num_steps=20, device="cpu")
    vec = _unit_vec(1)
    spikes = encoder.encode(vec)
    assert spikes.shape == (20, 512)
    assert torch.all((spikes == 0.0) | (spikes == 1.0))

    snn = SurveillanceSNN(num_classes=2)
    idx_to_label = {0: 1, 1: 2}
    c1, c2 = _unit_vec(10), _unit_vec(20)
    centroids = {1: (c1, "Alice"), 2: (c2, "Bob")}

    engine = HybridDecisionEngine(snn_model=snn, idx_to_label=idx_to_label, device="cpu")

    # 1. CNN baseline never invokes SNN
    res_cnn = engine.decide(c1, centroids, mode="cnn_baseline", use_temporal=False)
    assert res_cnn.snn_invoked is False
    assert res_cnn.outcome == "recognized"
    assert res_cnn.person_id == 1

    # 2. Static hybrid always invokes SNN
    res_static = engine.decide(c1, centroids, mode="static_hybrid", use_temporal=False)
    assert res_static.snn_invoked is True

    # 3. Adaptive hybrid skips SNN on clear high-confidence, high-margin match
    res_adapt_clear = engine.decide(c1, centroids, mode="adaptive_hybrid", quality_score=0.9, use_temporal=False)
    assert res_adapt_clear.snn_invoked is False
    assert res_adapt_clear.person_id == 1

    # 4. Adaptive hybrid invokes SNN on borderline quality or ambiguous input
    ambiguous = (c1 + c2) / np.linalg.norm(c1 + c2)
    res_adapt_ambig = engine.decide(ambiguous, centroids, mode="adaptive_hybrid", quality_score=0.9, use_temporal=False)
    assert res_adapt_ambig.snn_invoked is True

    # 5. Open-set unknown probe is rejected (not recognized)
    unknown = _unit_vec(999)
    res_unk = engine.decide(unknown, centroids, mode="cnn_baseline", use_temporal=False)
    assert res_unk.is_stranger is True
    assert res_unk.person_id is None
    assert res_unk.outcome in {"unidentified", "uncertain"}


def test_benchmark_service_reproducibility():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        org = Organization(name="Bench Org")
        db.add(org)
        db.commit()
        db.refresh(org)

        for idx in range(1, 5):
            subj = Subject(
                name=f"Subject {idx}",
                employee_id=f"EMP-{idx}",
                department="Sec",
                organization_id=org.id,
            )
            db.add(subj)
            db.commit()
            db.refresh(subj)

            base = _unit_vec(idx * 100)
            for j in range(4):
                noisy = base + np.random.default_rng(idx * 10 + j).normal(0, 0.03, 512).astype(np.float32)
                noisy /= np.linalg.norm(noisy)
                db.add(Embedding(subject_id=subj.id, organization_id=org.id, vector=noisy, is_centroid=0))
            db.add(Embedding(subject_id=subj.id, organization_id=org.id, vector=base, is_centroid=1))
            db.commit()

        svc = BenchmarkService()
        report = svc.run_benchmark(db, org_id=org.id, seed=42, warmup_runs=1, latency_repeats=2, include_snn_ablation=True)

        assert set(report["modes"].keys()) == {
            "cnn_baseline",
            "snn_only",
            "static_hybrid",
            "adaptive_hybrid",
            "mlp_ablation",
        }
        assert report["methodology"]["split"] == "subject_stratified_held_out_zero_leakage"
        assert report["modes"]["cnn_baseline"]["accuracy"] == 1.0
        assert "fpir" in report["modes"]["cnn_baseline"]
        assert "fnir" in report["modes"]["cnn_baseline"]
        assert "recognition_coverage" in report["modes"]["cnn_baseline"]
        assert "confusion_matrix" in report["modes"]["cnn_baseline"]
        assert len(report["snn_step_ablation"]) == 10
        assert {row["encoding"] for row in report["snn_step_ablation"]} == {"poisson", "signed_poisson", "rate", "latency"}
        assert report["modes"]["adaptive_hybrid"]["snn_invocation_rate"] < 1.0

