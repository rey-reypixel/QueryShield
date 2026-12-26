import numpy as np

from vdp.river import WINDOW, risk_from_peak, satellite_sees_flood, simulate


def test_same_seed_same_river():
    a, b = (simulate(np.random.default_rng(3), "flood") for _ in range(2))
    assert np.array_equal(a["level"], b["level"])


def test_a_fault_changes_the_gauge_but_not_the_river():
    a = simulate(np.random.default_rng(3), "calm")
    b = simulate(np.random.default_rng(3), "calm", "stuck_high")
    assert np.array_equal(a["truth"], b["truth"]) and a["risk"] == b["risk"] < 20
    assert b["level"].max() > 1 > a["level"].max()


def test_risk_scale_and_pairing():
    assert risk_from_peak(0.3) == 0 and risk_from_peak(1.31) == 100
    assert 66 < risk_from_peak(1.0) < 70
    rng = np.random.default_rng(0)
    assert satellite_sees_flood(rng, np.full(108, 1.2), 1)
    assert not satellite_sees_flood(rng, np.full(108, 0.4), 1)
    assert len(simulate(rng, "rain")["level"]) == WINDOW
