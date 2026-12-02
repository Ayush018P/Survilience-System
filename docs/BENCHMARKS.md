# NeuroGuard AI — Benchmark Methodology & Results

## 1. Methodology
- **Scope:** Recognition-head-only evaluation (`512-d embeddings -> Decision Engine`), isolated from camera capture, MTCNN detection, and YOLOv8n object detection.
- **Split:** Subject-stratified held-out split (`subject_stratified_held_out_zero_leakage`). For each eligible subject (`>= 2` embeddings), `N - 1` embeddings form the training set and centroids; `1` embedding is held out for testing. When `>= 4` subjects exist, 1 subject is held out completely as an open-set unknown probe.
- **Zero-Leakage Fairness:** Both `SurveillanceSNN` (`40` epochs, `lr=0.002`) and the 3-layer `NonSpikingMLP` ablation (`60` epochs, `lr=0.005`) are trained strictly on `X_train` within the benchmark run.
- **Reproduction Command:**
  ```powershell
  .\venv\Scripts\python.exe -c "import json; from backend.database.session import SessionLocal; from backend.services.benchmark_service import benchmark_service; db=SessionLocal(); print(json.dumps(benchmark_service.run_benchmark(db, org_id=1), indent=2)); db.close()"
  ```

---

## 2. Environment & Dataset Composition
- **Environment:** Python `3.12.7`, PyTorch `2.2.0`, CPU execution (`CUDA: False`), `seed=42`, `warmup_runs=2`.
- **Dataset Composition (`data/neuroguard.db`, `org_id=1`):**
  - `total_subjects`: `12`
  - `seeded_subjects_detected`: `10` (`EMP1001..EMP1010`, legacy synthetic vectors)
  - `real_enrolled_subjects`: `2`
  - `mean_inter_class_cosine`: `0.7496` (max `0.9474`)
  - `validation_status`: `preliminary_mixed_seeded_and_enrolled`

---

## 3. Measured Comparative Results (Preliminary)

| Approach | Accuracy | Macro F1 | FAR | FRR | Avg Latency (ms) | SNN Invocation Rate |
|---|---:|---:|---:|---:|---:|---:|
| `cnn_baseline` | `0.2727` | `0.1970` | `0.9000` | `0.0000` | `0.365` | `0.0000` |
| `snn_only` | `0.2727` | `0.1875` | `1.0000` | `0.0909` | `89.469` | `1.0000` |
| `static_hybrid` | `0.2727` | `0.1970` | `0.9000` | `0.0000` | `95.770` | `1.0000` |
| `adaptive_hybrid` | `0.2727` | `0.1970` | `0.9000` | `0.0000` | `53.043` | `0.9091` |
| `mlp_ablation` | `0.3636` | `0.2833` | `1.0000` | `0.2727` | `0.243` | `0.0000` |

### End-to-End CPU Pipeline Latency (480×360 active-motion frames)
- **Before Phase 2/Optimization (`yolov8s.pt`, `imgsz=640`, no stride):** `291.4 ms` avg (~`3.4 FPS`).
- **After Optimization (`yolov8n.pt`, `imgsz=320`, stride=3, event debounce):** `50.8 ms` avg (~`19.7 FPS`).

---

## 4. Latency Anomaly Investigation & SNN Step Ablation
- **Earlier Latency Anomaly (`95.77 ms` vs `53.04 ms`):** With `repeats=3` alternating warm-up runs, `static_hybrid` measured `61.374 ± 8.953 ms` and `adaptive_hybrid` measured `60.524 ± 9.833 ms`. The earlier `44.61%` difference on a single 11-sample pass was CPU scheduling variance rather than adaptive SNN skipping.
- **Calibration Diagnostics (Seeded/Mixed Dataset):** `genuine_mean_cosine = 0.9011`, `impostor_mean_cosine = 0.8332`, `separation_gap = 0.0680` (`mean_inter_class_cosine = 0.9245`), confirming that the poor baseline accuracy (`0.20–0.2727`) originates from overlapping legacy seeded vectors rather than MTCNN/FaceNet preprocessing.
- **SNN Spike-Step Ablation (`epochs=30`, `lr=0.002`, CPU):**
  - `10` steps: `14.081 ms`, `5.9` spikes, `acc = 0.0`
  - `20` steps: `27.924 ms`, `11.6` spikes, `acc = 0.0`
  - `30` steps: `43.653 ms`, `23.3` spikes, `acc = 0.0`
  - `50` steps: `61.732 ms`, `30.7` spikes, `acc = 0.1`

---

## 5. Observations & Limitations
1. **Data Leakage Correction:** An earlier preliminary run evaluated pre-trained checkpoint `v1782316448`, producing an artificial `100%` SNN accuracy due to training-set leakage. Removing leakage lowered `snn_only` to `0.2727–0.3000`—comparable to `cnn_baseline`.
2. **Legacy Seeded Vectors:** The 10 legacy seeded subjects (`EMP1001..EMP1010`) have `0.7496–0.9245` mean inter-class cosine similarity, causing `preliminary_insufficient_real_data` status.
## 6. Controlled Synthetic-Cluster Experiment (15 Subjects + 10 Unknowns)

> **Important Caveat:** The results below were measured on a **controlled synthetic-cluster simulation** (15 orthogonal-base 512-d subjects × 8 train / 3 test + 10 independent unknown subjects × 3 probes, `std=0.025`, `SignedOnOffEncoder`, `num_steps=30`, `AdamW`, `uncertainty_aware` fusion, CPU). They validate pipeline correctness and optimization mechanics—**not** real-world facial recognition performance.

| Approach | Accuracy | Macro F1 | FPIR | FNIR | Coverage | Avg Latency (ms) | SNN Invocation |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cnn_baseline` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` | `2.183` | `0.0%` |
| `snn_only` | `1.0000` | `1.0000` | `0.2333` | `0.0000` | `1.0000` | `49.628` | `100.0%` |
| `static_hybrid` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` | `82.286` | `100.0%` |
| `adaptive_hybrid` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` | `3.349` | `0.0%` |
| `mlp_ablation` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` | `0.384` | `0.0%` |

### Key Experimental Observations
1. **Adaptive Speedup (`24.57×`):** On well-separated clusters, `adaptive_hybrid` (`3.349 ms`) ran **24.57× faster** than `static_hybrid` (`82.286 ms`) because CNN confidence and margin exceeded thresholds, resulting in **`0%` SNN invocation**.
2. **Difficult-Sample SNN Invocation:** On controlled ambiguous midpoint probes and borderline-quality inputs (`quality_score = 0.35 < 0.45`), `adaptive_hybrid` properly invoked the SNN (`snn_invoked = True`).
3. **Open-Set `snn_only` FPIR (`23.33%`):** Closed-set Softmax classification in `snn_only` lacks an open-set rejection boundary, producing a `23.33%` FPIR on unknown probes—whereas `cnn_baseline`, `static_hybrid`, and `adaptive_hybrid` achieved `0.0%` FPIR via calibrated cosine rejection.
4. **Remaining Real-World Blocker:** Real-world validation requires enrolling 15–20 consented participants across independent capture sessions (`dataset_scope="real_only"`) before claiming production recognition accuracy.

