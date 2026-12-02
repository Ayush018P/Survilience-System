# NeuroGuard AI — Autonomous Edge Intelligence for Security Operations

**NeuroGuard AI** is a privacy-conscious, offline-capable Security Operations Center (SOC) platform that combines **Hybrid CNN–SNN facial recognition**, **deterministic zone access policies**, and **tool-calling AI operations agents** for controlled-access facilities.

> **Deployment Scope:** Designed and validated for controlled pilot deployments and research evaluation. See [Known Limitations](#known-limitations) and [Benchmark Summary](#actual-benchmark-summary) before any real-world deployment.

---

## 1. Business Problem & Target Users

Traditional surveillance systems passively record video, requiring human operators to manually monitor feeds, correlate alerts, and investigate incidents. Conventional face recognition pipelines also struggle with motion blur, low lighting, temporal prediction jitter, and treating any unknown face as an automatic threat.

NeuroGuard AI addresses these operational problems for **facility security teams and administrators** in controlled-access environments (corporate offices, server rooms, industrial sites) through:

- **Offline Edge Perception:** Runs locally without sending raw biometric images or embeddings to external APIs.
- **Quality-Gated Hybrid CNN–SNN Inference:** Rejects blurry/underexposed crops (`low_quality_rejected`) instead of forcing predictions, and combines `InceptionResnetV1` (CNN) embeddings with Poisson-encoded Leaky Integrate-and-Fire (`snntorch`) spiking inference.
- **Deterministic Policy Governance:** Unknown identities in public zones are logged as informational (`unidentified`) rather than automatic threats; restricted-zone or watchlist events trigger deduplicated `Incident` records.
- **Human-Supervised Agentic Operations:** Three AI agents query real backend tools with full audit trails (`AgentRun`), proposing escalations or dismissals via `PendingApproval` for explicit human authorization.

---

## 2. System Architecture

```mermaid
flowchart LR
  Cam["Webcam / RTSP Stream"] --> Gate["Motion Gate & FaceQualityAssessor"]
  Gate --> CNN["MTCNN + InceptionResnetV1 (512-d)"]
  CNN --> Cosine["Calibrated Cosine Baseline"]
  CNN --> Poisson["Poisson Spike Encoder (T=50) -> LIF SNN"]
  Cosine --> Hybrid["Adaptive Hybrid Decision Engine"]
  Poisson --> Hybrid
  Cam --> YOLO["YOLOv8n Object Context (Stride=3)"]
  Hybrid --> Policy["Deterministic PolicyEngine"]
  YOLO --> Policy
  Policy --> DB["SQLite / PostgreSQL (Events, Incidents, Approvals, AuditLog)"]
  DB --> Agents["Tool-Calling Analyst, Triage & Policy Agents (Offline Fallback + Optional Groq)"]
  Agents --> UI["7-Section Enterprise SOC UI (React + Vite)"]
```

---

## 3. Core Capabilities

### Hybrid CNN–SNN Recognition & Model Lab
- **4 Inference Modes:** `cnn_baseline`, `snn_only` (over CNN embeddings), `static_hybrid`, and `adaptive_hybrid` (conditionally invokes SNN on uncertain confidence, narrow top-1/top-2 margin, or borderline image quality).
- **Reproducible 5-Mode Benchmark:** Evaluates all 4 modes plus a 3-layer `NonSpikingMLP` ablation on subject-stratified held-out splits with zero data leakage ([BENCHMARKS.md](docs/BENCHMARKS.md)).

### Agentic Security Operations
- **Security Analyst Agent (`POST /api/agents/analyst/query`):** Investigates incidents, events, cameras, policies, and model metrics via 8 Pydantic-validated, organization-isolated tools (`ToolRegistry`). Automatically falls back to deterministic offline execution when `GROQ_API_KEY` is absent or unreachable.
- **Autonomous Incident Triage Agent (`POST /api/agents/triage/{id}`):** Correlates events, checks zone policies, documents uncertainties, and produces structured Incident Briefs.
- **Proactive Policy & Alert Agent (`POST /api/agents/policy/scan`):** Scans open/recurring incidents and queues `PendingApproval` actions—never executing consequential actions without human operator approval.

### 7-Section Enterprise SOC Interface
1. **Security Overview** (`/overview`) — Cameras, open incidents, pending approvals, FPS/latency, health, and recent agent runs.
2. **Live Monitoring** (`/monitoring`) — Camera/zone selection, 4-mode switcher, quality/margin/SNN invocation telemetry.
3. **Incident Center** (`/incidents`) — Filterable incident queue, correlated evidence, AI triage, human review, CSV/PDF export.
4. **AI Operations** (`/ai-ops`) — Security Analyst with live tool-call traces, Pending Approvals queue, `AgentRun` audit log.
5. **Access & Zone Management** (`/access`) — Subject enrollment, biometric purge, RTSP cameras, zones, and access policies.
6. **Model Lab** (`/models`) — SNN training controls, checkpoint rollback, and 5-mode comparative benchmark charts/tables.
7. **System Settings** (`/settings`) — Inference thresholds, offline-only toggle, service diagnostics, and admin RBAC user management.

---

## 4. Operational Workflow

`First-Run Admin Setup (/login)` → `Camera & Zone Configuration (/access)` → `Consented Subject Enrollment (/access)` → `Access Policy Setup (/access)` → `Live Monitoring (/monitoring)` → `Deterministic Event & Incident Generation` → `AI Triage & Analyst Investigation (/ai-ops)` → `Human Approval & Resolution (/incidents)` → `CSV / PDF Reporting`

---

## 5. Quick Start

### Local Development
1. **Configure Environment:**
   ```powershell
   copy .env.example .env
   ```
   Edit `.env` to set a strong `JWT_SECRET` (and optionally `GROQ_API_KEY` for online LLM tool-calling; leave blank for 100% offline deterministic mode).
2. **Start Backend (FastAPI):**
   ```powershell
   .\venv\Scripts\uvicorn.exe backend.main:app --host 0.0.0.0 --port 8000
   ```
3. **Start Frontend (React + Vite):**
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
4. Open **http://localhost:3000** and complete **First-Run Administrator Onboarding** (API docs at http://localhost:8000/docs).

### Docker Compose
```bash
cp .env.example .env
docker compose up --build -d
```

---

## 6. Actual Benchmark Summary (Preliminary)

Evaluated on CPU (`PyTorch 2.2.0`, `seed=42`) using a subject-stratified held-out split with zero data leakage:

| Mode | Accuracy | Macro F1 | Avg Latency (ms) | SNN Invocation |
|---|---:|---:|---:|---:|
| `cnn_baseline` | `0.2727` | `0.1970` | `0.365` | `0.0%` |
| `snn_only` | `0.2727` | `0.1875` | `89.469` | `100.0%` |
| `static_hybrid` | `0.2727` | `0.1970` | `95.770` | `100.0%` |
| `adaptive_hybrid` | `0.2727` | `0.1970` | `53.043` | `90.9%` |
| `mlp_ablation` | `0.3636` | `0.2833` | `0.243` | `0.0%` |

> **Important:** The local database currently contains **10 legacy seeded synthetic subjects** (`mean_inter_class_cosine = 0.7496`) and **2 real enrolled subjects**. These results are **preliminary** and do not support claims of SNN superiority over CNN on real-world faces. See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for full methodology and findings.

---

## 7. Testing

```powershell
# Backend integration, RBAC, AI research, policy, agent & resilience tests (12 tests)
.\venv\Scripts\pytest.exe

# Frontend production build
cd frontend && npm run build
```

---

## 8. Privacy, Security & Known Limitations

- **Privacy:** Raw facial images are not transmitted to external LLMs; `ToolRegistry` exposes only operational metadata and event summaries. Subjects can be purged along with all embeddings via `/api/users/{id}`.
- **Security:** Passwords hashed with `bcrypt`; endpoints protected by HS256 JWT + RBAC (`admin`, `operator`, `viewer`); WebSockets authenticated via `verify_ws_token`; consequential actions require `PendingApproval`.
- **Known Limitations:**
  - Preliminary benchmark accuracy is limited by legacy seeded synthetic vectors in the local DB.
  - SNN operates over CNN-generated 512-d embeddings rather than raw event-camera pixels.
  - CPU-only inference (`yolov8n.pt` + `MTCNN` + `InceptionResnetV1`) achieves ~19.7 FPS on 480px frames with 3-frame YOLO stride.
  - Object detection uses standard COCO `yolov8n.pt` classes (`cell phone`, `knife`, `scissors`, `baseball bat`, `remote`), not specialized security weapon weights.
