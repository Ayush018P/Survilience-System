"""
NeuroGuard AI - Spike Encoding Strategies
==========================================
Converts continuous 512-dimensional embeddings into discrete spike trains:
  - PoissonSpikeEncoder:  Baseline stochastic rate coding (512-d)
  - SignedOnOffEncoder:   Information-preserving ON/OFF dual-channel Poisson coding (1024-d)
  - RateSpikeEncoder:     Deterministic fixed-scale rate coding (512-d)
  - LatencySpikeEncoder:  Time-to-first-spike latency coding (512-d)
"""

import numpy as np
import torch

from backend.config import settings


class PoissonSpikeEncoder:
    """
    Baseline stochastic Poisson spike encoder.
    Maps each embedding dimension to [0, 1] firing probability.
    """

    def __init__(self, num_steps: int = None, device: str = None):
        self.num_steps = num_steps or settings.NUM_SPIKE_STEPS
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")

    def _normalize(self, embedding: torch.Tensor) -> torch.Tensor:
        min_val = embedding.min(dim=-1, keepdim=True)[0]
        max_val = embedding.max(dim=-1, keepdim=True)[0]
        range_val = max_val - min_val
        range_val[range_val == 0] = 1.0
        return (embedding - min_val) / range_val

    def encode(self, embedding: np.ndarray) -> torch.Tensor:
        tensor = torch.tensor(embedding, dtype=torch.float32, device=self.device).unsqueeze(0)
        return self.encode_batch(tensor).squeeze(1)

    def encode_batch(self, embeddings: torch.Tensor) -> torch.Tensor:
        rates = self._normalize(embeddings)
        rates_expanded = rates.unsqueeze(0).repeat(self.num_steps, 1, 1)
        return (torch.rand_like(rates_expanded) < rates_expanded).float()


class SignedOnOffEncoder(PoissonSpikeEncoder):
    """
    Dual-channel ON/OFF Poisson encoder (512 -> 1024).
    Preserves negative FaceNet embedding values without shifting zero:
      - ON  channels [0:512]:   positive magnitudes clamp(x / scale, 0, 1)
      - OFF channels [512:1024]: negative magnitudes clamp(-x / scale, 0, 1)
    """

    def __init__(self, num_steps: int = None, device: str = None, scale: float = 0.25):
        super().__init__(num_steps=num_steps, device=device)
        self.scale = scale

    def _to_on_off_rates(self, embeddings: torch.Tensor) -> torch.Tensor:
        on_rates = torch.clamp(embeddings / self.scale, min=0.0, max=1.0)
        off_rates = torch.clamp(-embeddings / self.scale, min=0.0, max=1.0)
        return torch.cat([on_rates, off_rates], dim=-1)

    def encode_batch(self, embeddings: torch.Tensor) -> torch.Tensor:
        rates = self._to_on_off_rates(embeddings)
        rates_expanded = rates.unsqueeze(0).repeat(self.num_steps, 1, 1)
        return (torch.rand_like(rates_expanded) < rates_expanded).float()


class RateSpikeEncoder(PoissonSpikeEncoder):
    """
    Deterministic fixed-scale rate encoder (512-d).
    Produces evenly spaced spikes over num_steps proportional to fixed-scale rate.
    """

    def __init__(self, num_steps: int = None, device: str = None, scale: float = 0.25):
        super().__init__(num_steps=num_steps, device=device)
        self.scale = scale

    def encode_batch(self, embeddings: torch.Tensor) -> torch.Tensor:
        rates = torch.clamp((embeddings + self.scale) / (2.0 * self.scale), min=0.0, max=1.0)
        batch_size, feat_dim = rates.shape
        spikes = torch.zeros((self.num_steps, batch_size, feat_dim), device=embeddings.device, dtype=torch.float32)
        acc = torch.zeros_like(rates)
        for t in range(self.num_steps):
            acc = acc + rates
            fired = (acc >= 1.0).float()
            acc = acc - fired
            spikes[t] = fired
        return spikes


class LatencySpikeEncoder(PoissonSpikeEncoder):
    """
    Time-to-first-spike (TTFS) latency encoder (512-d).
    Higher normalized activation fires earlier in the spike window.
    """

    def encode_batch(self, embeddings: torch.Tensor) -> torch.Tensor:
        rates = self._normalize(embeddings)
        batch_size, feat_dim = rates.shape
        spikes = torch.zeros((self.num_steps, batch_size, feat_dim), device=embeddings.device, dtype=torch.float32)
        fire_steps = torch.clamp(((1.0 - rates) * (self.num_steps - 1)).long(), 0, self.num_steps - 1)
        t_idx = fire_steps.unsqueeze(0)
        spikes.scatter_(0, t_idx, (rates > 0.05).float().unsqueeze(0))
        return spikes
