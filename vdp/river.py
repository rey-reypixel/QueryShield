"""SIMULATED river gauge and soil-moisture probe.

Levels are ratios of bankfull height: 1.0 means the river is about to spill.
One sample is 10 minutes. The model sees 12 hours and forecasts the next 6.
"""
import numpy as np

WINDOW, HORIZON = 72, 36
KINDS = ("calm", "rain", "flood")
FAULTS = ("none", "spikes", "stuck_high", "ramp", "stuck_low")
UPSTREAM_LEAD = 18      # water shows upstream about 3 h before it reaches the gauge


def risk_from_peak(peak: float) -> float:
    """Training target: 70 is just over bankfull, 85 is about 17% over it."""
    return float(np.clip((peak - 0.4) / 0.9, 0, 1) * 100)


def _smooth_noise(rng, n, scale):
    x = np.cumsum(rng.normal(0, 1, n + 20))
    x = np.convolve(x - x.mean(), np.ones(21) / 21, "valid")[:n]
    return scale * x / (np.abs(x).max() + 1e-6)


def simulate(rng, kind: str, fault: str = "none", peak=None, onset=None, rise=None,
             local_rain=None, length=WINDOW, fault_start=None) -> dict:
    """One episode: what the river did, and what the (maybe broken) gauge said."""
    n = length + HORIZON
    t = np.arange(n)
    base = rng.uniform(0.25, 0.5)
    truth = base + _smooth_noise(rng, n, 0.03)
    onset = rng.uniform(-10, WINDOW + 10) if onset is None else onset
    if kind != "calm":
        lo, hi = (0.55, 0.95) if kind == "rain" else (1.02, 1.5)
        peak = rng.uniform(lo, hi) if peak is None else peak
        rise = rng.uniform(15, 45) if rise is None else rise
        z = np.clip((t - onset) / rise, 0, None)
        hump = np.where(z < 1, z * z * (3 - 2 * z), np.exp(-(z - 1) / 4))
        truth = truth + (peak - base) * hump
    # Some floods come from rain far upstream; some local rain causes no flood.
    # So moisture alone cannot settle whether a rising gauge is genuine.
    if local_rain is None:
        local_rain = rng.random() < (0.7 if kind != "calm" else 0.35)
    moist = rng.uniform(0.2, 0.4) + _smooth_noise(rng, n, 0.03)
    if local_rain:
        moist = moist + rng.uniform(0.2, 0.45) / (1 + np.exp(-(t - onset + 6) / 5))
    seen = truth[:length] + rng.normal(0, 0.008, length)
    # Faults begin over the same span as floods. If they never began near the end,
    # "a rise that just started" would give real floods away.
    begin = int(rng.integers(-10, length - 1)) if fault_start is None else fault_start
    start = max(begin, 0)
    if fault == "spikes":
        hit = rng.random(length) < 0.15
        hit[:start] = False
        hit[-1] = True
        seen = np.where(hit, rng.uniform(1.1, 1.6, length), seen)
    elif fault == "stuck_high":
        seen[start:] = rng.uniform(1.1, 1.6)
    elif fault == "ramp":            # failing transducer that looks like a flood
        z = np.clip((np.arange(length) - begin) / rng.uniform(15, 45), 0, 1)
        seen = seen + (rng.uniform(1.05, 1.5) - base) * z * z * (3 - 2 * z)
    elif fault == "stuck_low":       # gauge washed away, repeats its last value
        seen[start:] = seen[start]
    return {"level": np.clip(seen, 0, 2), "moisture": np.clip(moist[:length], 0, 1),
            "truth": truth, "peak": float(truth[length - 1:].max()),
            "risk": risk_from_peak(truth[length - 1:].max())}


def satellite_sees_flood(rng, truth, age_h: float) -> bool:
    """SIMULATED pairing rule: does an image this old show flood water upstream?"""
    i = int(WINDOW - 1 - age_h * 6 + UPSTREAM_LEAD)
    r = truth[max(i, 0)]
    return bool(rng.random() < np.clip((r - 0.75) / 0.25, 0, 1))
