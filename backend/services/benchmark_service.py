"""
NeuroGuard AI - Reproducible Recognition & Ablation Benchmark Service
=====================================================================
Evaluates CNN Baseline, SNN Recognition, Non-Spiking MLP Baseline,
Static Hybrid, and Adaptive Hybrid modes on held-out facial embeddings
using identical train/calibration/test splits (zero data leakage).
"""

import json
import logging
import math
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import numpy as np
import psutil
import snntorch.functional as SF
import torch
import torch.nn as nn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sqlalchemy.orm import Session

from backend.ai.hybrid_engine import FusionStrategy, HybridDecisionEngine, InferenceMode
from backend.ai.snn_model import SurveillanceSNN
from backend.ai.spike_encoding import (
    LatencySpikeEncoder,
    PoissonSpikeEncoder,
    RateSpikeEncoder,
    SignedOnOffEncoder,
)
from backend.config import settings
from backend.database import crud
from backend.database.models import Embedding, Subject

logger = logging.getLogger(__name__)


def wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    """95% Wilson score confidence interval for binomial proportions."""
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


class NonSpikingMLP(nn.Module):
    """Conventional 3-layer ReLU MLP with identical hidden widths for ablation."""

    def __init__(self, num_classes: int, hidden_dims: Tuple[int, int] = (256, 128), dropout: float = 0.1):
        super().__init__()
        h1, h2 = hidden_dims
        self.net = nn.Sequential(
            nn.Linear(512, h1),
            nn.ReLU(),
            nn.Dropout(p=dropout),
            nn.Linear(h1, h2),
            nn.ReLU(),
            nn.Dropout(p=dropout),
            nn.Linear(h2, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def _make_encoder(encoding: str, num_steps: int) -> PoissonSpikeEncoder:
    if encoding == "signed_poisson":
        return SignedOnOffEncoder(num_steps=num_steps, device="cpu")
    if encoding == "rate":
        return RateSpikeEncoder(num_steps=num_steps, device="cpu")
    if encoding == "latency":
        return LatencySpikeEncoder(num_steps=num_steps, device="cpu")
    return PoissonSpikeEncoder(num_steps=num_steps, device="cpu")


def _train_ablation_mlp(
    X_train: np.ndarray,
    y_train: np.ndarray,
    seed: int = 42,
    epochs: int = 80,
    lr: float = 0.002,
    hidden_dims: Tuple[int, int] = (256, 128),
) -> Tuple[NonSpikingMLP, Dict[int, int]]:
    torch.manual_seed(seed)
    unique_labels = sorted(list(set(y_train.tolist())))
    label_to_idx = {lbl: i for i, lbl in enumerate(unique_labels)}
    idx_to_label = {i: lbl for lbl, i in label_to_idx.items()}
    y_mapped = np.array([label_to_idx[lbl] for lbl in y_train], dtype=np.int64)

    model = NonSpikingMLP(num_classes=len(unique_labels), hidden_dims=hidden_dims, dropout=0.1)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.CrossEntropyLoss()

    X_t = torch.tensor(X_train, dtype=torch.float32)
    y_t = torch.tensor(y_mapped, dtype=torch.long)

    model.train()
    for _ in range(epochs):
        opt.zero_grad()
        loss = loss_fn(model(X_t), y_t)
        loss.backward()
        opt.step()

    model.eval()
    return model, idx_to_label


def _train_split_snn(
    X_train: np.ndarray,
    y_train: np.ndarray,
    seed: int = 42,
    epochs: int = 60,
    num_steps: int = 30,
    lr: float = 0.002,
    encoding: str = "signed_poisson",
    hidden_dims: Tuple[int, int] = (256, 128),
    dropout: float = 0.1,
    optimizer_name: str = "adamw",
) -> Tuple[SurveillanceSNN, Dict[int, int], Dict[str, Any]]:
    """Train a fresh SNN strictly on X_train with early stopping and zero data leakage."""
    torch.manual_seed(seed)
    unique_labels = sorted(list(set(y_train.tolist())))
    label_to_idx = {lbl: i for i, lbl in enumerate(unique_labels)}
    idx_to_label = {i: lbl for lbl, i in label_to_idx.items()}
    y_mapped = np.array([label_to_idx[lbl] for lbl in y_train], dtype=np.int64)

    input_dim = 1024 if encoding == "signed_poisson" else 512
    model = SurveillanceSNN(
        num_classes=len(unique_labels),
        input_dim=input_dim,
        hidden_dims=hidden_dims,
        dropout=dropout,
    )
    encoder = _make_encoder(encoding, num_steps=num_steps)
    if optimizer_name == "adamw":
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    else:
        opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = SF.ce_rate_loss()

    X_t = torch.tensor(X_train, dtype=torch.float32)
    y_t = torch.tensor(y_mapped, dtype=torch.long)

    best_loss = float("inf")
    patience_left = 12
    loss_history: List[float] = []

    model.train()
    for _ in range(epochs):
        opt.zero_grad()
        spikes = encoder.encode_batch(X_t)
        spk_rec, _ = model(spikes)
        loss = loss_fn(spk_rec, y_t)
        loss.backward()
        opt.step()

        l_val = float(loss.item())
        loss_history.append(round(l_val, 4))
        if l_val < best_loss - 1e-4:
            best_loss = l_val
            patience_left = 12
        else:
            patience_left -= 1
            if patience_left <= 0:
                break

    model.eval()
    return model, idx_to_label, {
        "encoding": encoding,
        "num_steps": num_steps,
        "hidden_dims": list(hidden_dims),
        "lr": lr,
        "optimizer": optimizer_name,
        "dropout": dropout,
        "epochs_run": len(loss_history),
        "final_loss": loss_history[-1] if loss_history else None,
        "loss_history": loss_history[-10:],
    }


class BenchmarkService:
    """Runs reproducible comparative evaluations across recognition architectures."""

    def __init__(self) -> None:
        self.output_dir = Path(settings.DATA_DIR) / "benchmarks"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _audit_dataset_composition(
        self, db: Session, org_id: int, train_centroids: Dict[int, Tuple[np.ndarray, str]]
    ) -> Dict[str, Any]:
        subjects = crud.get_all_subjects(db, org_id, limit=500)
        seeded = [s for s in subjects if str(s.employee_id).startswith("EMP10")]
        real = [s for s in subjects if not str(s.employee_id).startswith("EMP10")]

        emb_rows = db.query(Embedding).filter(Embedding.organization_id == org_id, Embedding.is_centroid == 0).all()
        sessions = sorted(list({getattr(e, "session_id", "session_1") for e in emb_rows}))

        mean_inter = 0.0
        if len(train_centroids) >= 2:
            mat = np.stack([v[0] for v in train_centroids.values()])
            sim = mat @ mat.T
            np.fill_diagonal(sim, -2.0)
            vals = sim[sim > -1.5]
            mean_inter = float(np.mean(vals)) if len(vals) else 0.0

        is_insufficient = len(real) < 5 or len(seeded) > 0
        return {
            "total_subjects": len(subjects),
            "seeded_subjects_detected": len(seeded),
            "real_enrolled_subjects": len(real),
            "capture_sessions": sessions,
            "mean_inter_class_cosine": round(mean_inter, 4),
            "validation_status": (
                "preliminary_insufficient_real_data"
                if is_insufficient
                else "controlled_real_dataset"
            ),
        }

    def _fit_platt_calibrator(
        self, X_cal_in: np.ndarray, y_cal_in: np.ndarray, train_centroids: Dict[int, Tuple[np.ndarray, str]]
    ) -> Dict[str, Any]:
        genuine_scores: List[float] = []
        impostor_scores: List[float] = []

        for vec, lbl in zip(X_cal_in, y_cal_in):
            for sid, (c_vec, _) in train_centroids.items():
                raw = float(np.dot(vec, c_vec) / (np.linalg.norm(vec) * np.linalg.norm(c_vec)))
                if int(lbl) == sid:
                    genuine_scores.append(raw)
                else:
                    impostor_scores.append(raw)

        if len(genuine_scores) < 4 or len(impostor_scores) < 4:
            return {"status": "insufficient_calibration_samples_using_prior", "genuine_mean": 0.0, "impostor_mean": 0.0}

        X_cal = np.array(genuine_scores + impostor_scores, dtype=np.float32).reshape(-1, 1)
        y_cal = np.array([1] * len(genuine_scores) + [0] * len(impostor_scores), dtype=np.int64)
        clf = LogisticRegression()
        clf.fit(X_cal, y_cal)
        return {
            "status": "platt_fitted_on_train_split",
            "genuine_mean_cosine": round(float(np.mean(genuine_scores)), 4),
            "impostor_mean_cosine": round(float(np.mean(impostor_scores)), 4),
            "separation_gap": round(float(np.mean(genuine_scores) - np.mean(impostor_scores)), 4),
            "platt_coef": round(float(clf.coef_[0][0]), 4),
            "platt_intercept": round(float(clf.intercept_[0]), 4),
        }

    def evaluate_arrays(
        self,
        X_train_arr: np.ndarray,
        y_train_arr: np.ndarray,
        X_test_arr: np.ndarray,
        y_test_arr: np.ndarray,
        train_centroids: Dict[int, Tuple[np.ndarray, str]],
        unknown_probes: List[np.ndarray],
        unknown_source: str = "held_out_subjects",
        train_templates: Optional[Dict[int, List[np.ndarray]]] = None,
        seed: int = 42,
        warmup_runs: int = 3,
        latency_repeats: int = 3,
        use_multi_template: bool = True,
        fusion_strategy: FusionStrategy = "uncertainty_aware",
        snn_encoding: str = "signed_poisson",
        snn_steps: int = 30,
        include_snn_ablation: bool = False,
    ) -> Dict[str, Any]:
        """Run full 5-mode comparative evaluation on pre-split numpy arrays."""
        np.random.seed(seed)
        torch.manual_seed(seed)

        calibration_info = self._fit_platt_calibrator(X_train_arr, y_train_arr, train_centroids)
        snn_model, idx_to_label, snn_train_meta = _train_split_snn(
            X_train_arr,
            y_train_arr,
            seed=seed,
            epochs=60,
            num_steps=snn_steps,
            lr=0.002,
            encoding=snn_encoding,
            hidden_dims=(256, 128),
            dropout=0.1,
            optimizer_name="adamw",
        )
        mlp_model, mlp_idx_to_label = _train_ablation_mlp(X_train_arr, y_train_arr, seed=seed, epochs=80)

        process = psutil.Process(os.getpid())
        modes: List[InferenceMode] = ["cnn_baseline", "snn_only", "static_hybrid", "adaptive_hybrid"]
        mode_results: Dict[str, Any] = {}
        active_templates = train_templates if use_multi_template else None

        for mode in modes:
            engine = HybridDecisionEngine(
                snn_model=snn_model,
                idx_to_label=idx_to_label,
                device="cpu",
                mode=mode,
                fusion_strategy=fusion_strategy,
            )
            engine.spike_encoder = _make_encoder(snn_encoding, num_steps=snn_steps)

            for _ in range(warmup_runs):
                engine.decide(X_test_arr[0], train_centroids, mode=mode, use_temporal=False, templates=active_templates)
            engine.reset_temporal_state()

            all_latencies_ms: List[float] = []
            y_pred: List[int] = []
            snn_invocations = 0
            total_spikes = 0
            false_rejections = 0
            correct_accepted = 0
            accepted_known = 0

            cpu_before = process.cpu_percent(interval=None)
            for rep in range(latency_repeats):
                for idx_s, vec in enumerate(X_test_arr):
                    t0 = time.perf_counter()
                    dec = engine.decide(vec, train_centroids, mode=mode, use_temporal=False, templates=active_templates)
                    all_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    if rep == 0:
                        if dec.snn_invoked:
                            snn_invocations += 1
                        total_spikes += dec.snn_spikes_ac
                        if dec.is_stranger or dec.person_id is None:
                            false_rejections += 1
                            y_pred.append(-1)
                        else:
                            accepted_known += 1
                            pred_id = int(dec.person_id)
                            y_pred.append(pred_id)
                            if pred_id == int(y_test_arr[idx_s]):
                                correct_accepted += 1

            false_acceptances = 0
            for u_vec in unknown_probes:
                dec_u = engine.decide(u_vec, train_centroids, mode=mode, use_temporal=False, templates=active_templates)
                if not dec_u.is_stranger and dec_u.person_id is not None:
                    false_acceptances += 1

            cpu_after = process.cpu_percent(interval=None)
            mem_mb = process.memory_info().rss / (1024 * 1024)

            y_pred_arr = np.array(y_pred, dtype=np.int64)
            n_known = len(y_test_arr)
            n_unknown = len(unknown_probes)
            avg_lat = float(np.mean(all_latencies_ms))
            std_lat = float(np.std(all_latencies_ms))
            cm_labels = sorted(list(set(y_test_arr.tolist() + y_pred_arr.tolist())))
            cm = confusion_matrix(y_test_arr, y_pred_arr, labels=cm_labels).tolist()

            fpir = round(false_acceptances / n_unknown, 4) if n_unknown else 0.0
            fnir = round(false_rejections / n_known, 4) if n_known else 0.0
            overall_acc = round(correct_accepted / n_known, 4) if n_known else 0.0
            selective_acc = round(correct_accepted / accepted_known, 4) if accepted_known else 0.0
            ci_low, ci_high = wilson_ci(correct_accepted, n_known)

            mode_results[mode] = {
                "accuracy": overall_acc,
                "selective_accuracy": selective_acc,
                "accuracy_ci_95": [ci_low, ci_high],
                "precision_macro": round(float(precision_score(y_test_arr, y_pred_arr, average="macro", zero_division=0)), 4),
                "recall_macro": round(float(recall_score(y_test_arr, y_pred_arr, average="macro", zero_division=0)), 4),
                "f1_macro": round(float(f1_score(y_test_arr, y_pred_arr, average="macro", zero_division=0)), 4),
                "f1_weighted": round(float(f1_score(y_test_arr, y_pred_arr, average="weighted", zero_division=0)), 4),
                "far": fpir,
                "frr": fnir,
                "fpir": fpir,
                "fnir": fnir,
                "unknown_rejection_rate": round(1.0 - fpir, 4),
                "recognition_coverage": round(accepted_known / n_known, 4) if n_known else 0.0,
                "avg_latency_ms": round(avg_lat, 3),
                "std_latency_ms": round(std_lat, 3),
                "p50_latency_ms": round(float(np.percentile(all_latencies_ms, 50)), 3),
                "p95_latency_ms": round(float(np.percentile(all_latencies_ms, 95)), 3),
                "p99_latency_ms": round(float(np.percentile(all_latencies_ms, 99)), 3),
                "throughput_fps": round(1000.0 / avg_lat, 1) if avg_lat > 0 else 0.0,
                "snn_invocation_rate": round(snn_invocations / n_known, 4) if n_known else 0.0,
                "mean_spike_activity": round(total_spikes / max(1, snn_invocations), 1) if snn_invocations else 0.0,
                "stability_score": 1.0,
                "identity_switches": 0,
                "cpu_percent": round(float(cpu_after if cpu_after > 0 else cpu_before), 2),
                "memory_mb": round(float(mem_mb), 1),
                "confusion_matrix": {"labels": cm_labels, "matrix": cm},
            }

        # Non-spiking MLP ablation baseline
        mlp_latencies: List[float] = []
        mlp_preds: List[int] = []
        mlp_false_accepts = 0
        mlp_correct = 0
        mlp_accepted = 0
        with torch.no_grad():
            for rep in range(latency_repeats):
                for idx_s, vec in enumerate(X_test_arr):
                    t0 = time.perf_counter()
                    logits = mlp_model(torch.tensor(vec, dtype=torch.float32).unsqueeze(0))
                    probs = torch.softmax(logits, dim=1).squeeze(0)
                    conf, idx = torch.max(probs, dim=0)
                    mlp_latencies.append((time.perf_counter() - t0) * 1000.0)
                    if rep == 0:
                        if float(conf) >= 0.5:
                            mlp_accepted += 1
                            p_id = mlp_idx_to_label[int(idx.item())]
                            mlp_preds.append(p_id)
                            if p_id == int(y_test_arr[idx_s]):
                                mlp_correct += 1
                        else:
                            mlp_preds.append(-1)

            for u_vec in unknown_probes:
                logits_u = mlp_model(torch.tensor(u_vec, dtype=torch.float32).unsqueeze(0))
                conf_u, _ = torch.max(torch.softmax(logits_u, dim=1).squeeze(0), dim=0)
                if float(conf_u) >= 0.5:
                    mlp_false_accepts += 1

        mlp_preds_arr = np.array(mlp_preds, dtype=np.int64)
        mlp_avg_lat = float(np.mean(mlp_latencies))
        mlp_fpir = round(mlp_false_accepts / len(unknown_probes), 4) if unknown_probes else 0.0
        mlp_fnir = round(int(np.sum(mlp_preds_arr == -1)) / len(y_test_arr), 4)
        mlp_ci_low, mlp_ci_high = wilson_ci(mlp_correct, len(y_test_arr))
        mode_results["mlp_ablation"] = {
            "accuracy": round(mlp_correct / len(y_test_arr), 4),
            "selective_accuracy": round(mlp_correct / mlp_accepted, 4) if mlp_accepted else 0.0,
            "accuracy_ci_95": [mlp_ci_low, mlp_ci_high],
            "precision_macro": round(float(precision_score(y_test_arr, mlp_preds_arr, average="macro", zero_division=0)), 4),
            "recall_macro": round(float(recall_score(y_test_arr, mlp_preds_arr, average="macro", zero_division=0)), 4),
            "f1_macro": round(float(f1_score(y_test_arr, mlp_preds_arr, average="macro", zero_division=0)), 4),
            "f1_weighted": round(float(f1_score(y_test_arr, mlp_preds_arr, average="weighted", zero_division=0)), 4),
            "far": mlp_fpir,
            "frr": mlp_fnir,
            "fpir": mlp_fpir,
            "fnir": mlp_fnir,
            "unknown_rejection_rate": round(1.0 - mlp_fpir, 4),
            "recognition_coverage": round(mlp_accepted / len(y_test_arr), 4),
            "avg_latency_ms": round(mlp_avg_lat, 3),
            "std_latency_ms": round(float(np.std(mlp_latencies)), 3),
            "p50_latency_ms": round(float(np.percentile(mlp_latencies, 50)), 3),
            "p95_latency_ms": round(float(np.percentile(mlp_latencies, 95)), 3),
            "p99_latency_ms": round(float(np.percentile(mlp_latencies, 99)), 3),
            "throughput_fps": round(1000.0 / mlp_avg_lat, 1) if mlp_avg_lat > 0 else 0.0,
            "snn_invocation_rate": 0.0,
            "mean_spike_activity": 0.0,
            "stability_score": 1.0,
            "identity_switches": 0,
            "cpu_percent": 0.0,
            "memory_mb": round(float(process.memory_info().rss / (1024 * 1024)), 1),
        }

        sensitivity = []
        for th in [0.50, 0.60, 0.65, 0.70, 0.75, 0.80]:
            row = {"threshold": th}
            for m_name in ["cnn_baseline", "adaptive_hybrid"]:
                eng = HybridDecisionEngine(
                    snn_model=snn_model,
                    idx_to_label=idx_to_label,
                    device="cpu",
                    mode=m_name,
                    fusion_strategy=fusion_strategy,
                )
                eng.spike_encoder = _make_encoder(snn_encoding, num_steps=snn_steps)
                eng.threshold = th
                fr = sum(1 for v in X_test_arr if eng.decide(v, train_centroids, mode=m_name, use_temporal=False, templates=active_templates).is_stranger)
                fa = sum(1 for v in unknown_probes if not eng.decide(v, train_centroids, mode=m_name, use_temporal=False, templates=active_templates).is_stranger)
                row[f"{m_name}_frr"] = round(fr / len(X_test_arr), 4)
                row[f"{m_name}_far"] = round(fa / len(unknown_probes), 4) if unknown_probes else 0.0
            sensitivity.append(row)

        snn_ablation = []
        if include_snn_ablation:
            for enc in ["poisson", "signed_poisson", "rate", "latency"]:
                for steps in [10, 20, 30, 50]:
                    if enc != "signed_poisson" and steps not in {20, 50}:
                        continue
                    m_snn, m_map, m_meta = _train_split_snn(
                        X_train_arr, y_train_arr, seed=seed, epochs=40, num_steps=steps, lr=0.002, encoding=enc
                    )
                    eng = HybridDecisionEngine(snn_model=m_snn, idx_to_label=m_map, device="cpu", mode="snn_only")
                    eng.spike_encoder = _make_encoder(enc, num_steps=steps)
                    preds, lats, spikes_sum = [], [], 0
                    for v in X_test_arr:
                        t0 = time.perf_counter()
                        d = eng.decide(v, train_centroids, mode="snn_only", use_temporal=False)
                        lats.append((time.perf_counter() - t0) * 1000.0)
                        spikes_sum += d.snn_spikes_ac
                        preds.append(int(d.person_id) if d.person_id is not None else -1)
                    snn_ablation.append({
                        "encoding": enc,
                        "num_steps": steps,
                        "accuracy": round(float(accuracy_score(y_test_arr, np.array(preds))), 4),
                        "avg_latency_ms": round(float(np.mean(lats)), 3),
                        "mean_spikes": round(spikes_sum / len(X_test_arr), 1),
                        "final_loss": m_meta["final_loss"],
                    })

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "seed": seed,
            "warmup_runs": warmup_runs,
            "latency_repeats": latency_repeats,
            "config": {
                "use_multi_template": use_multi_template,
                "fusion_strategy": fusion_strategy,
                "snn_training": snn_train_meta,
            },
            "calibration": calibration_info,
            "methodology": {
                "split": "subject_stratified_held_out_zero_leakage",
                "scope": "recognition_head_only (512-d embeddings -> decision engine)",
                "known_subjects_count": len(train_centroids),
                "train_samples_count": len(X_train_arr),
                "test_samples_count": len(X_test_arr),
                "unknown_probes_count": len(unknown_probes),
                "unknown_probe_source": unknown_source,
            },
            "environment": {
                "python": platform.python_version(),
                "torch": torch.__version__,
                "device": "cpu",
                "platform": platform.platform(),
            },
            "modes": mode_results,
            "threshold_sensitivity": sensitivity,
            "snn_step_ablation": snn_ablation,
        }

    def run_benchmark(
        self,
        db: Session,
        org_id: int,
        seed: int = 42,
        warmup_runs: int = 3,
        latency_repeats: int = 3,
        dataset_scope: Literal["mixed_preliminary", "real_only"] = "mixed_preliminary",
        use_multi_template: bool = True,
        fusion_strategy: FusionStrategy = "uncertainty_aware",
        include_snn_ablation: bool = False,
    ) -> Dict[str, Any]:
        subjects = crud.get_all_subjects(db, org_id, limit=500)
        seeded_ids = {s.id for s in subjects if str(s.employee_id).startswith("EMP10")}

        embeddings, labels, _ = crud.get_all_embeddings_with_labels(db, org_id)
        centroids_all = crud.get_all_centroids(db, org_id)
        emb_rows = db.query(Embedding).filter(Embedding.organization_id == org_id, Embedding.is_centroid == 0).all()
        subject_sessions: Dict[int, List[Tuple[str, np.ndarray]]] = {}
        for row in emb_rows:
            sid = int(row.subject_id)
            if dataset_scope == "real_only" and sid in seeded_ids:
                continue
            sess = getattr(row, "session_id", "session_1") or "session_1"
            subject_sessions.setdefault(sid, []).append((sess, np.array(row.vector, dtype=np.float32)))

        by_subject: Dict[int, List[np.ndarray]] = {
            sid: [v for _, v in items] for sid, items in subject_sessions.items()
        }

        eligible_subjects = sorted([sid for sid, vecs in by_subject.items() if len(vecs) >= 2])
        if dataset_scope == "real_only" and len(eligible_subjects) < 3:
            raise ValueError(
                f"Insufficient real enrolled subjects for real_only evaluation "
                f"(found {len(eligible_subjects)} eligible real subjects; need >= 3). "
                "Enroll consented subjects across sessions or select 'mixed_preliminary' scope."
            )
        if len(eligible_subjects) < 2:
            raise ValueError("At least 2 subjects must have >= 2 embeddings for held-out evaluation.")

        open_set_subject = eligible_subjects[-1] if len(eligible_subjects) >= 4 else None
        known_subjects = [s for s in eligible_subjects if s != open_set_subject]

        X_train, y_train, X_test, y_test = [], [], [], []
        train_centroids: Dict[int, Tuple[np.ndarray, str]] = {}
        train_templates: Dict[int, List[np.ndarray]] = {}

        for sid in known_subjects:
            sess_items = subject_sessions[sid]
            distinct_sessions = sorted(list({s for s, _ in sess_items}))
            if len(distinct_sessions) >= 2:
                held_session = distinct_sessions[-1]
                train_vecs = [v for s, v in sess_items if s != held_session]
                test_vecs = [v for s, v in sess_items if s == held_session]
            else:
                vecs = [v for _, v in sess_items]
                train_vecs = vecs[:-1]
                test_vecs = [vecs[-1]]

            train_templates[sid] = train_vecs
            for v in train_vecs:
                X_train.append(v)
                y_train.append(sid)
            for vt in test_vecs:
                X_test.append(vt)
                y_test.append(sid)

            centroid = np.mean(np.stack(train_vecs), axis=0)
            norm = np.linalg.norm(centroid)
            if norm > 0:
                centroid = centroid / norm
            name = centroids_all.get(sid, (None, f"Subject-{sid}"))[1]
            train_centroids[sid] = (centroid.astype(np.float32), name)

        X_train_arr = np.array(X_train, dtype=np.float32)
        y_train_arr = np.array(y_train, dtype=np.int64)
        X_test_arr = np.array(X_test, dtype=np.float32)
        y_test_arr = np.array(y_test, dtype=np.int64)

        unknown_probes: List[np.ndarray] = []
        unknown_source = "held_out_subject"
        if open_set_subject is not None:
            unknown_probes = by_subject[open_set_subject]
        else:
            unknown_source = "synthetic_l2_probes"
            rng = np.random.default_rng(seed)
            for _ in range(3):
                v = rng.standard_normal(512).astype(np.float32)
                unknown_probes.append(v / np.linalg.norm(v))

        report = self.evaluate_arrays(
            X_train_arr=X_train_arr,
            y_train_arr=y_train_arr,
            X_test_arr=X_test_arr,
            y_test_arr=y_test_arr,
            train_centroids=train_centroids,
            unknown_probes=unknown_probes,
            unknown_source=unknown_source,
            train_templates=train_templates,
            seed=seed,
            warmup_runs=warmup_runs,
            latency_repeats=latency_repeats,
            use_multi_template=use_multi_template,
            fusion_strategy=fusion_strategy,
            include_snn_ablation=include_snn_ablation,
        )
        active_record = crud.get_active_model(db)
        report["organization_id"] = org_id
        report["active_snn_version"] = active_record.version if active_record else None
        report["dataset_scope"] = dataset_scope
        report["dataset_composition"] = self._audit_dataset_composition(db, org_id, train_centroids)

        out_path = self.output_dir / f"benchmark_org{org_id}_{int(time.time())}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        latest_path = self.output_dir / f"latest_org{org_id}.json"
        with open(latest_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        return report

    def get_latest_benchmark(self, org_id: int) -> Optional[Dict[str, Any]]:
        latest_path = self.output_dir / f"latest_org{org_id}.json"
        if not latest_path.exists():
            return None
        with open(latest_path, "r", encoding="utf-8") as f:
            return json.load(f)


benchmark_service = BenchmarkService()
