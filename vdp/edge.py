"""Data acquisition and verification (110): edge device (115) and gateway (121)."""
import numpy as np
from scipy.interpolate import CubicSpline

from .crypto import KeyHolder, sha256, verify


def fill_gaps(values) -> list:
    """Preprocessing unit (118): cubic-spline interpolation of missing samples."""
    v = np.array([np.nan if x is None else x for x in values], dtype=float)
    ok = np.isfinite(v)
    if ok.sum() < 4:
        raise ValueError("too few valid samples to interpolate")
    if not ok.all():
        idx = np.arange(len(v))
        filled = CubicSpline(idx[ok], v[ok])(idx)
        # A spline can overshoot in a gap, and must not extrapolate past the ends.
        filled = np.clip(filled, v[ok].min(), v[ok].max())
        first, last = idx[ok][0], idx[ok][-1]
        filled[:first], filled[last + 1:] = v[first], v[last]
        v = np.where(ok, v, filled)
    return [round(float(x), 5) for x in v]


class EdgeDevice:
    """Microcontroller (116) plus secure enclave (117). Signs data at its origin."""

    def __init__(self, device_id: str):
        self.device_id = device_id
        self._enclave = KeyHolder(device_id)
        self.public_key = self._enclave.public_key
        self._seq = 0

    def capture(self, kind: str, data: dict, timestamp: float) -> dict:
        self._seq += 1
        payload = {"device": self.device_id, "seq": self._seq, "time": timestamp,
                   "kind": kind, "data": data}
        return {"payload": payload, "hash": sha256(payload),
                "signature": self._enclave.sign(payload)}


class Rejected(Exception):
    """The message failed a check. The text says which one."""


class IngestionGateway:
    """Secure ingestion gateway (121). Nothing unverified gets past it."""

    def __init__(self):
        self._devices, self._last_seq = {}, {}

    def register(self, device: EdgeDevice):
        self._devices[device.device_id] = device.public_key

    def accept(self, msg: dict) -> dict:
        try:
            p, digest, sig = msg["payload"], msg["hash"], msg["signature"]
            device, seq = p["device"], p["seq"]
        except (KeyError, TypeError):
            raise Rejected("malformed message") from None
        if device not in self._devices:
            raise Rejected("unknown device")
        if sha256(p) != digest:
            raise Rejected("hash mismatch: the data changed after it was captured")
        if not verify(self._devices[device], p, sig):
            raise Rejected("invalid signature: not signed by this device")
        if seq <= self._last_seq.get(device, 0):
            raise Rejected("replayed message")
        self._last_seq[device] = seq
        return p
