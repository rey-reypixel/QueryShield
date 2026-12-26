"""Multi-modal model (126): CNN for radar images, LSTM for the river, late fusion (128)."""
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
from torchvision.models import resnet18

# Fixed z-score constants for the two river channels (level ratio, moisture).
RIVER_MEAN = torch.tensor([0.55, 0.40])
RIVER_STD = torch.tensor([0.30, 0.18])
MAX_AGE_H = 72.0


class SpatialNet(nn.Module):
    """ResNet-18 encoder with a small decoder that draws the flood map."""

    def __init__(self, weights=None):
        super().__init__()
        r = resnet18(weights=weights)
        self.stem = nn.Sequential(r.conv1, r.bn1, r.relu)
        self.pool = r.maxpool
        self.l1, self.l2, self.l3, self.l4 = r.layer1, r.layer2, r.layer3, r.layer4
        self.lat = nn.ModuleList([nn.Conv2d(c, 64, 1) for c in (64, 64, 128, 256, 512)])
        self.smooth = nn.ModuleList([nn.Conv2d(64, 64, 3, padding=1) for _ in range(4)])
        self.head = nn.Conv2d(64, 1, 1)
        self.vector = nn.Linear(512, 32)
        self.fraction = nn.Linear(32, 1)      # training aid only, see flooded_fraction

    def forward(self, x):
        """x: N,3,256,256 in 0..1. Returns flood logits and the 32-d vector."""
        a = self.stem((x - 0.45) / 0.225)
        b = self.l1(self.pool(a))
        c = self.l2(b)
        d = self.l3(c)
        e = self.l4(d)
        y = self.lat[4](e)
        for i, skip in zip((3, 2, 1, 0), (d, c, b, a)):
            y = F.interpolate(y, scale_factor=2, mode="nearest") + self.lat[i](skip)
            y = F.relu(self.smooth[i](y))
        mask = F.interpolate(self.head(y), scale_factor=2, mode="bilinear", align_corners=False)
        v = F.relu(self.vector(e.mean((2, 3))))
        return mask[:, 0], v


def flooded_fraction(mask_logits):
    """Share of the tile the flood map marks. On validation regions this beat a
    separate output trained to predict the fraction (AUC 0.985 against 0.964)."""
    return (mask_logits > 0).float().mean((1, 2))


class TemporalNet(nn.Module):
    def __init__(self, hidden=48):
        super().__init__()
        self.lstm = nn.LSTM(2, hidden, batch_first=True)

    def forward(self, river):
        z = (river - RIVER_MEAN.to(river)) / RIVER_STD.to(river)
        return self.lstm(z)[1][0][-1]


class RiskNet(nn.Module):
    """Late fusion (128): LSTM state, the CNN's flooded fraction and image age -> 0..100.

    The CNN's 32-number vector was tried here too. With about 1,200 training tiles
    it memorised them and did worse on new regions than the fraction alone.

    use_image=False gives the sensor-only baseline: same LSTM, no satellite.
    """

    def __init__(self, use_image=True):
        super().__init__()
        self.use_image = use_image
        self.temporal = TemporalNet()
        self.dense = nn.Sequential(nn.Linear(48 + (2 if use_image else 0), 64), nn.ReLU(),
                                   nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, river, fraction=None, age_h=None):
        h = self.temporal(river)
        if self.use_image:
            h = torch.cat([h, fraction[:, None], age_h[:, None] / MAX_AGE_H], 1)
        return 100 * torch.sigmoid(self.dense(h))[:, 0]


def river_tensor(level, moisture) -> torch.Tensor:
    return torch.tensor(np.stack([level, moisture], -1), dtype=torch.float32)
