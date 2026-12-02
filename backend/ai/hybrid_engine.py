"""
NeuroGuard AI - Adaptive Hybrid Decision Engine
================================================
Supports four experimentally comparable inference modes:
  1. cnn_baseline    - FaceNet 512-d cosine similarity only
  2. snn_only        - Poisson spike encoding + LIF SNN classification only
  3. static_hybrid   - Always executes both CNN and SNN branches
  4. adaptive_hybrid - Conditionally invokes SNN on uncertain/low-margin/borderline-quality inputs
"""

import logging
from collections import deque
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np
import torch

from backend.ai.snn_model import SurveillanceSNN
from backend.ai.spike_encoding import PoissonSpikeEncoder, SignedOnOffEncoder
from backend.config import settings

logger = logging.getLogger(__name__)

InferenceMode = Literal["cnn_baseline", "snn_only", "static_hybrid", "adaptive_hybrid"]
FusionStrategy = Literal["cnn_priority", "weighted_calibrated", "agreement_based", "uncertainty_aware"]


class DecisionResult:
    """Holds the final recognition decision, component scores, and uncertainty telemetry."""

    def __init__(
        self,
        person_id: Optional[int],
        person_name: str,
        confidence: float,
        is_stranger: bool,
        snn_score: float,
        cosine_score: float,
        snn_spikes_ac: int = 0,
        is_identity_switch: bool = False,
        stability_score: float = 0.0,
        outcome: str = "unidentified",
        snn_invoked: bool = False,
        similarity_margin: float = 0.0,
        inference_mode: str = "adaptive_hybrid",
    ):
        self.person_id = person_id
        self.person_name = person_name
        self.confidence = confidence
        self.is_stranger = is_stranger
        self.snn_score = snn_score
        self.cosine_score = cosine_score
        self.snn_spikes_ac = snn_spikes_ac
        self.is_identity_switch = is_identity_switch
        self.stability_score = stability_score
        self.outcome = outcome
        self.snn_invoked = snn_invoked
        self.similarity_margin = similarity_margin
        self.inference_mode = inference_mode


class HybridDecisionEngine:
    """
    Evaluates 512-d facial embeddings using CNN cosine similarity and/or
    Poisson-encoded LIF SNN inference with open-set rejection and temporal stability.
    """

    def __init__(
        self,
        snn_model: Optional[SurveillanceSNN] = None,
        idx_to_label: Optional[Dict[int, int]] = None,
        device: str = None,
        mode: InferenceMode = "adaptive_hybrid",
        fusion_strategy: FusionStrategy = "uncertainty_aware",
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.snn_model = snn_model.to(self.device) if snn_model else None
        self.idx_to_label = idx_to_label or {}
        self.mode: InferenceMode = mode
        self.fusion_strategy: FusionStrategy = fusion_strategy

        if snn_model is not None and getattr(snn_model, "input_dim", 512) == 1024:
            self.spike_encoder = SignedOnOffEncoder(
                num_steps=settings.NUM_SPIKE_STEPS,
                device=self.device,
            )
        else:
            self.spike_encoder = PoissonSpikeEncoder(
                num_steps=settings.NUM_SPIKE_STEPS,
                device=self.device,
            )

        self.snn_weight = settings.SNN_WEIGHT
        self.cosine_weight = settings.COSINE_WEIGHT
        self.threshold = settings.RECOGNITION_THRESHOLD
        self.uncertain_band = 0.06  # Band below threshold labeled 'uncertain' instead of clean 'unidentified'
        self.adaptive_high_conf = 0.80
        self.adaptive_min_margin = 0.05

        total_weight = self.snn_weight + self.cosine_weight
        if total_weight > 0:
            self.snn_weight /= total_weight
            self.cosine_weight /= total_weight

        self.history_size = 5
        self.prediction_history = deque(maxlen=self.history_size)
        self.total_detections = 0
        self.total_identity_switches = 0
        self.last_identity = None

    def reset_temporal_state(self) -> None:
        """Reset temporal history between independent benchmark runs or camera streams."""
        self.prediction_history.clear()
        self.total_detections = 0
        self.total_identity_switches = 0
        self.last_identity = None

    def _cosine_similarity(self, vec1: np.ndarray, vec2: np.ndarray) -> float:
        denom = float(np.linalg.norm(vec1) * np.linalg.norm(vec2))
        if denom == 0.0:
            return 0.0
        return float(np.dot(vec1, vec2) / denom)

    def _calibrate_cosine(self, raw_sim: float) -> float:
        """
        Map raw cosine similarity [-1, 1] to a calibrated confidence in [0, 1]
        using logistic scaling centered at 0.50 (orthogonal 0.0 -> ~0.007, 0.70 -> ~0.88).
        """
        z = max(-20.0, min(20.0, 10.0 * (raw_sim - 0.50)))
        return float(1.0 / (1.0 + np.exp(-z)))

    def _get_best_cosine_match(
        self,
        embedding: np.ndarray,
        centroids: Dict[int, Tuple[np.ndarray, str]],
        templates: Optional[Dict[int, List[np.ndarray]]] = None,
    ) -> Tuple[Optional[int], str, float, float]:
        """Return (best_id, best_name, calibrated_top1_score, top1_minus_top2_margin)."""
        if not centroids:
            return None, "Unknown", 0.0, 0.0

        scored = []
        for uid, (centroid_vec, name) in centroids.items():
            if templates and uid in templates and len(templates[uid]) > 0:
                sim = max(self._cosine_similarity(embedding, t_vec) for t_vec in templates[uid])
            else:
                sim = self._cosine_similarity(embedding, centroid_vec)
            cal_score = self._calibrate_cosine(sim)
            scored.append((cal_score, uid, name))

        scored.sort(key=lambda x: x[0], reverse=True)
        top1_score, best_id, best_name = scored[0]
        top2_score = scored[1][0] if len(scored) > 1 else 0.0
        margin = max(0.0, float(top1_score - top2_score))
        return best_id, best_name, float(top1_score), margin

    def _get_snn_prediction(self, embedding: np.ndarray) -> Tuple[Optional[int], float, int]:
        """Run Poisson spike encoding + LIF SNN forward pass."""
        if not self.snn_model or not self.idx_to_label:
            return None, 0.0, 0

        try:
            self.snn_model.eval()
            with torch.no_grad():
                spikes = self.spike_encoder.encode(embedding)
                spikes_batch = spikes.unsqueeze(1).to(self.device)
                spk_rec, _ = self.snn_model(spikes_batch)
                spike_counts = spk_rec.sum(dim=0)
                total_spikes = int(spike_counts.sum().item())

                temperature = 2.0
                probs = torch.softmax(spike_counts.float() / temperature, dim=1).squeeze(0)
                max_prob, max_idx = torch.max(probs, dim=0)

                class_idx = max_idx.item()
                prob_val = float(max_prob.item())
                user_id = self.idx_to_label.get(class_idx)
                return user_id, prob_val, total_spikes
        except Exception as e:
            logger.error(f"SNN prediction failed: {e}")
            return None, 0.0, 0

    def decide(
        self,
        embedding: np.ndarray,
        centroids: Dict[int, Tuple[np.ndarray, str]],
        mode: Optional[InferenceMode] = None,
        quality_score: float = 1.0,
        use_temporal: bool = True,
        templates: Optional[Dict[int, List[np.ndarray]]] = None,
        fusion_strategy: Optional[FusionStrategy] = None,
    ) -> DecisionResult:
        """
        Execute recognition decision under the requested mode with uncertainty
        and open-set rejection handling.
        """
        active_mode: InferenceMode = mode or self.mode
        active_fusion: FusionStrategy = fusion_strategy or self.fusion_strategy
        cos_id, cos_name, cos_score, margin = self._get_best_cosine_match(embedding, centroids, templates=templates)

        if cos_id is None and active_mode != "snn_only":
            return DecisionResult(
                None, "Unidentified", 0.0, True, 0.0, 0.0,
                outcome="unidentified", snn_invoked=False,
                similarity_margin=0.0, inference_mode=active_mode,
            )

        snn_id: Optional[int] = None
        snn_score: float = 0.0
        snn_spikes: int = 0
        snn_invoked: bool = False
        disagreed: bool = False

        if active_mode == "cnn_baseline":
            final_id, final_name, final_confidence = cos_id, cos_name, cos_score

        elif active_mode == "snn_only":
            snn_invoked = True
            snn_id, snn_score, snn_spikes = self._get_snn_prediction(embedding)
            if snn_id is None:
                return DecisionResult(
                    None, "Unidentified", 0.0, True, 0.0, cos_score,
                    snn_spikes_ac=snn_spikes, outcome="unidentified",
                    snn_invoked=True, similarity_margin=margin, inference_mode=active_mode,
                )
            final_id = snn_id
            final_name = centroids[snn_id][1] if snn_id in centroids else f"Subject-{snn_id}"
            final_confidence = snn_score

        else:
            # static_hybrid or adaptive_hybrid
            should_invoke_snn = (active_mode == "static_hybrid")
            if active_mode == "adaptive_hybrid":
                uncertain_cnn = cos_score < self.adaptive_high_conf
                low_margin = margin < self.adaptive_min_margin
                borderline_quality = quality_score < 0.45
                should_invoke_snn = uncertain_cnn or low_margin or borderline_quality

            if should_invoke_snn and self.snn_model is not None and self.idx_to_label:
                snn_invoked = True
                snn_id, snn_score, snn_spikes = self._get_snn_prediction(embedding)

            if snn_invoked and snn_id is not None and cos_id is not None:
                if snn_id == cos_id:
                    final_confidence = (self.snn_weight * snn_score) + (self.cosine_weight * cos_score)
                    final_id, final_name = cos_id, cos_name
                else:
                    disagreed = True
                    if active_fusion == "cnn_priority":
                        final_confidence = cos_score * 0.88
                        final_id, final_name = cos_id, cos_name
                    elif active_fusion == "weighted_calibrated":
                        final_confidence = (self.snn_weight * snn_score) + (self.cosine_weight * cos_score)
                        if (self.snn_weight * snn_score) > (self.cosine_weight * cos_score) and snn_id in centroids:
                            final_id, final_name = snn_id, centroids[snn_id][1]
                        else:
                            final_id, final_name = cos_id, cos_name
                    else:
                        # agreement_based or uncertainty_aware: do not force identity on conflict
                        final_confidence = min(cos_score, (self.snn_weight * snn_score) + (self.cosine_weight * cos_score)) * 0.85
                        final_id, final_name = cos_id, cos_name
            else:
                final_id, final_name, final_confidence = cos_id, cos_name, cos_score

        # Temporal smoothing & stability tracking
        is_switch = False
        if use_temporal:
            self.prediction_history.append(final_id)
            if len(self.prediction_history) > 2:
                history_list = list(self.prediction_history)
                most_common_id = max(set(history_list), key=history_list.count)
                if final_id != most_common_id and history_list.count(most_common_id) >= len(history_list) // 2:
                    if most_common_id is not None and most_common_id in centroids:
                        final_id = most_common_id
                        final_name = centroids[most_common_id][1]

            self.total_detections += 1
            if self.last_identity is not None and final_id != self.last_identity:
                self.total_identity_switches += 1
                is_switch = True
            self.last_identity = final_id
            stability_score = (
                1.0 - (self.total_identity_switches / self.total_detections)
                if self.total_detections > 0
                else 1.0
            )
        else:
            stability_score = 1.0

        # Calibrated open-set rejection and explicit uncertainty outcome
        eff_threshold = self.threshold if active_mode != "snn_only" else max(0.35, self.threshold - 0.15)
        conflict_reject = disagreed and active_fusion in {"agreement_based", "uncertainty_aware"}
        low_margin_uncertain = (
            active_fusion == "uncertainty_aware"
            and active_mode != "snn_only"
            and margin < 0.03
            and final_confidence < (eff_threshold + 0.10)
        )
        if final_confidence >= eff_threshold and not conflict_reject and not low_margin_uncertain:
            outcome = "recognized"
            is_stranger = False
        elif conflict_reject or low_margin_uncertain or final_confidence >= (eff_threshold - self.uncertain_band):
            outcome = "uncertain"
            is_stranger = True
            final_id = None
            final_name = "Uncertain"
        else:
            outcome = "unidentified"
            is_stranger = True
            final_id = None
            final_name = "Unidentified"

        return DecisionResult(
            person_id=final_id,
            person_name=final_name,
            confidence=round(float(final_confidence), 4),
            is_stranger=is_stranger,
            snn_score=round(float(snn_score), 4),
            cosine_score=round(float(cos_score), 4),
            snn_spikes_ac=snn_spikes,
            is_identity_switch=is_switch,
            stability_score=round(float(stability_score), 4),
            outcome=outcome,
            snn_invoked=snn_invoked,
            similarity_margin=round(float(margin), 4),
            inference_mode=active_mode,
        )
