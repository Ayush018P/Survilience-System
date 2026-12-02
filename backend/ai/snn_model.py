"""
NeuroGuard AI - Spiking Neural Network (SNN) Model
===================================================
3-layer feed-forward SNN using Leaky Integrate-and-Fire (LIF) neurons from snntorch.
Supports configurable input dimension (512 or 1024 signed ON/OFF), hidden widths,
and dropout regularization while preserving backward compatibility with saved checkpoints.
"""

import logging
from typing import Tuple

import snntorch as snn
import torch
import torch.nn as nn
from snntorch import surrogate

logger = logging.getLogger(__name__)


class SurveillanceSNN(nn.Module):
    """
    Spiking Neural Network for face recognition classification over CNN embeddings.
    Default architecture: Input (512) -> Linear(256) -> LIF -> Linear(128) -> LIF -> Linear(N) -> LIF
    """

    def __init__(
        self,
        num_classes: int,
        beta: float = 0.95,
        input_dim: int = 512,
        hidden_dims: Tuple[int, int] = (256, 128),
        dropout: float = 0.0,
    ):
        super().__init__()

        self.num_classes = num_classes
        self.input_dim = input_dim
        self.hidden_dims = hidden_dims
        h1, h2 = hidden_dims

        spike_grad = surrogate.fast_sigmoid(slope=25)
        self.drop = nn.Dropout(p=dropout) if dropout > 0.0 else nn.Identity()

        self.fc1 = nn.Linear(input_dim, h1)
        self.lif1 = snn.Leaky(beta=beta, learn_beta=True, spike_grad=spike_grad)

        self.fc2 = nn.Linear(h1, h2)
        self.lif2 = snn.Leaky(beta=beta, learn_beta=True, spike_grad=spike_grad)

        self.fc3 = nn.Linear(h2, num_classes)
        self.lif3 = snn.Leaky(beta=beta, learn_beta=True, spike_grad=spike_grad)

    def forward(self, spike_train: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        mem1 = self.lif1.init_leaky()
        mem2 = self.lif2.init_leaky()
        mem3 = self.lif3.init_leaky()

        spk3_rec = []
        mem3_rec = []
        num_steps = spike_train.size(0)

        for step in range(num_steps):
            cur_spk = spike_train[step]

            cur_1 = self.drop(self.fc1(cur_spk))
            spk1, mem1 = self.lif1(cur_1, mem1)

            cur_2 = self.drop(self.fc2(spk1))
            spk2, mem2 = self.lif2(cur_2, mem2)

            cur_3 = self.fc3(spk2)
            spk3, mem3 = self.lif3(cur_3, mem3)

            spk3_rec.append(spk3)
            mem3_rec.append(mem3)

        return torch.stack(spk3_rec, dim=0), torch.stack(mem3_rec, dim=0)
