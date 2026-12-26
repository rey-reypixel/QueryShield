"""Trusted execution environment (122) running the AI model (126).

SIMULATED: a real TEE isolates this in hardware. What is real here is the
interface: verified data in, a signed score out, and a fingerprint of the model
weights inside every signed score.
"""
import hashlib
from pathlib import Path

import numpy as np
import torch

from .crypto import KeyHolder
from .model import RiskNet, SpatialNet, flooded_fraction, river_tensor

MODELS = Path(__file__).resolve().parents[1] / "models"


def _load(net, path):
    state = torch.load(path, weights_only=True, map_location="cpu")
    net.load_state_dict({k: t.float() if t.is_floating_point() else t for k, t in state.items()})
    return net.eval()


class Enclave:
    def __init__(self, models: Path = MODELS):
        torch.set_num_threads(2)
        # oneDNN's LSTM fails on Apple chips for a single sequence. Plain kernels
        # are fast enough here and behave the same on every machine.
        torch.backends.mkldnn.enabled = False
        self.cnn = _load(SpatialNet(), models / "cnn.pt")
        self.fusion = _load(RiskNet(True), models / "fusion.pt")
        self.sensor_only = _load(RiskNet(False), models / "sensor_only.pt")
        self.model_hash = hashlib.sha256(
            (models / "cnn.pt").read_bytes() + (models / "fusion.pt").read_bytes()).hexdigest()
        self._key = KeyHolder("AI enclave")
        self.public_key = self._key.public_key

    @torch.no_grad()
    def read_image(self, tile: np.ndarray) -> dict:
        """tile: uint8 array, 3 x 256 x 256."""
        mask, _ = self.cnn(torch.from_numpy(tile[None].copy()).float() / 255)
        return {"mask": (mask[0] > 0).numpy(), "fraction": flooded_fraction(mask)}

    @torch.no_grad()
    def score(self, level, moisture, image: dict, age_h: float) -> dict:
        river = river_tensor(np.array([level]), np.array([moisture]))
        age = torch.tensor([min(age_h, 72.0)], dtype=torch.float32)
        return {"fused": round(float(self.fusion(river, image["fraction"], age)), 1),
                "sensor_only": round(float(self.sensor_only(river)), 1)}

    def sign_score(self, score, incident, region, time, evidence) -> dict:
        body = {"score": score, "incident": incident, "region": region, "time": time,
                "model": self.model_hash, "evidence": evidence}
        return {"type": "risk_score", "body": body, "signature": self._key.sign(body)}
