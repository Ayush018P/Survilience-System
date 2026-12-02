# Architecture Decision Records (ADRs)

## ADR-001: Hybrid CNN–SNN over FaceNet 512-d Embeddings
- **Context:** Edge surveillance requires accurate identity representation alongside temporal stability and research evaluation of spiking computation.
- **Decision:** Keep `MTCNN` + `InceptionResnetV1` (512-d) for feature extraction, and evaluate `SurveillanceSNN` (`512 -> 256 -> 128 -> N` LIF neurons via `snntorch`) over Poisson-encoded embeddings.
- **Trade-offs:** The SNN is not CNN-independent; it classifies CNN-extracted features. Latency on CPU is ~74–90 ms per SNN invocation vs. ~0.35 ms for cosine similarity.

## ADR-002: Logistic Calibration for Cosine Similarity
- **Context:** Raw `(cosine + 1) / 2` mapped orthogonal vectors (`sim = 0.0`) to `0.50` and `sim = 0.30` to `0.65`, inflating false acceptances.
- **Decision:** Replaced linear mapping with logistic calibration centered at `0.50`: `1 / (1 + exp(-10 * (sim - 0.50)))`.
- **Trade-offs:** Calibrated scores cleanly separate orthogonal vectors (`~0.007`) from strong matches (`~0.88+`), though per-deployment threshold tuning remains necessary.

## ADR-003: Adaptive Hybrid Inference Strategy
- **Context:** Invoking the SNN on every frame adds ~75–90 ms CPU latency per face.
- **Decision:** Added `adaptive_hybrid` mode, invoking the SNN only when calibrated CNN confidence `< 0.80`, top-1/top-2 margin `< 0.05`, or `quality_score < 0.45`.
- **Observed Result:** In preliminary benchmarking, `adaptive_hybrid` reduced SNN invocations by 9.1% and lowered average recognition-head latency from `95.77 ms` (`static_hybrid`) to `53.04 ms`.

## ADR-004: Deterministic Policy Engine & Human-in-the-Loop Approvals
- **Context:** Allowing an LLM to classify threats or execute security actions introduces hallucination and compliance risks.
- **Decision:** Access control (`PolicyEngine`) and `PendingApproval` gates are 100% deterministic. Unknown identity in a public zone is informational (`create_incident=False`), not a threat. Agents can investigate and propose actions, but operators must approve/reject them.

## ADR-005: Direct `bcrypt` + HS256 JWT over `passlib`
- **Context:** `passlib 1.7.4` raised `AttributeError: module 'bcrypt' has no attribute '__about__'` and `ValueError` against `bcrypt 4.x`.
- **Decision:** Use `bcrypt` directly in `auth_service.py` with HS256 JWTs and one-time serialized first-run admin setup (`/api/auth/setup`).

## ADR-006: SQLite + In-Memory Redis Fallback for Pilot Deployment
- **Context:** The legacy remote Supabase PostgreSQL instance was unreachable, and local environments may lack a running Redis daemon.
- **Decision:** Default to local SQLite (`data/neuroguard.db`, WAL mode) with SQLAlchemy ORM and `RedisService` in-memory fallback, while keeping PostgreSQL + Redis Compose support intact.

