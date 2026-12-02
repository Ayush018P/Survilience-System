# NeuroGuard AI — System Architecture

## 1. Component Responsibilities

| Layer | Modules | Responsibility |
|---|---|---|
| **API & Auth** | `backend/api/*`, `backend/services/auth_service.py` | FastAPI REST & WebSocket endpoints, HS256 JWT auth, `bcrypt` hashing, RBAC (`admin`/`operator`/`viewer`), tenant isolation (`org_id`). |
| **Perception & Hybrid CNN–SNN** | `backend/ai/*` | Motion filtering, `FaceQualityAssessor` + selective CLAHE, `MTCNN`, `InceptionResnetV1` (512-d), `PoissonSpikeEncoder`, LIF `SurveillanceSNN`, 4-mode `HybridDecisionEngine`, `YOLOv8n` context. |
| **Policy & Event Processing** | `backend/policies/policy_engine.py`, `backend/services/event_processor.py` | Deterministic zone/schedule/watchlist policy evaluation, 5-minute incident deduplication, `PendingApproval` generation, `AuditLog` persistence. |
| **Agentic Intelligence** | `backend/agents/*` | Validated `ToolRegistry` (8 org-scoped tools), `SecurityAnalystAgent` (Groq + deterministic offline fallback), `IncidentTriageAgent`, `PolicyAlertAgent`, `AgentRun` audit persistence. |
| **Persistence & Cache** | `backend/database/*`, `backend/services/redis_service.py` | SQLAlchemy ORM (SQLite/PostgreSQL), Redis Pub/Sub & centroid cache with automatic in-memory fallback. |
| **SOC Frontend** | `frontend/src/*` | 7-section React + Vite SOC interface with protected routes, live WebSocket telemetry, and Recharts model benchmarking. |

---

## 2. End-to-End Data Flow

1. **Acquisition:** Browser webcam (480px JPEG over `/ws/surveillance`) or RTSP camera stream (`cv2.VideoCapture`) delivers frames with `inference_mode` and `zone_name`.
2. **Quality & Perception:** `MotionDetector` skips static frames. `YOLOv8n` (`imgsz=320`, stride=3) extracts object context. `MTCNN` detects faces; `FaceQualityAssessor` rejects blurry/undersized/extreme-exposure crops (`low_quality_rejected`).
3. **Hybrid Recognition:** `InceptionResnetV1` extracts 512-d L2-normalized embeddings. `HybridDecisionEngine` runs `cnn_baseline`, `snn_only`, `static_hybrid`, or `adaptive_hybrid` (invoking `PoissonSpikeEncoder` + `SurveillanceSNN` when calibrated confidence `< 0.80`, margin `< 0.05`, or quality `< 0.45`).
4. **Policy & Incident Lifecycle:** Debounced events (`5s` normal, `2s` unidentified/threat) are persisted to `events` and evaluated by `PolicyEngine`. Policy violations create or update deduplicated `Incident` records; high/critical incidents create `PendingApproval` entries.
5. **Agentic Investigation & Human Review:** `IncidentTriageAgent` correlates events and documents uncertainties; `PolicyAlertAgent` proposes escalation/dismissal approvals; `SecurityAnalystAgent` answers operator queries via `ToolRegistry`. Operators resolve incidents and approve/reject actions with full `AuditLog` traceability.

---

## 3. Security Boundaries & Failure Recovery

- **Organization Isolation:** Every DB query in REST endpoints and `ToolRegistry` filters strictly by `user["org_id"]` from the verified JWT—never from request bodies or LLM arguments.
- **No Biometric Leakage:** External LLMs (`Groq`) receive only structured tool outputs (event IDs, timestamps, policy names, aggregate counts)—never face crops, 512-d vectors, or credentials.
- **Graceful Degradation:**
  - *Redis down:* `RedisService` operates in `_fallback_mode = True` (in-memory centroid cache, local `asyncio.Queue` pub/sub, and local training worker).
  - *SNN checkpoint missing:* `HybridDecisionEngine` falls back to `cnn_baseline` cosine matching.
  - *Groq API timeout/outage or `offline_only_mode=True`:* `SecurityAnalystAgent` executes `_run_offline_deterministic`.

