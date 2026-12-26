import copy

import pytest

from vdp.edge import EdgeDevice, IngestionGateway, Rejected, fill_gaps


@pytest.fixture
def pair():
    d, g = EdgeDevice("river-1"), IngestionGateway()
    g.register(d)
    return d, g


def test_genuine_reading_accepted(pair):
    d, g = pair
    assert g.accept(d.capture("level", {"m": 2.5}, 0))["data"]["m"] == 2.5


def test_changed_digit_rejected(pair):
    d, g = pair
    m = d.capture("level", {"m": 2.5}, 0)
    m["payload"]["data"]["m"] = 9.5
    with pytest.raises(Rejected, match="hash mismatch"):
        g.accept(m)


def test_attacker_who_recomputes_the_hash_is_still_rejected(pair):
    from vdp.crypto import sha256
    d, g = pair
    m = d.capture("level", {"m": 2.5}, 0)
    m["payload"]["data"]["m"] = 9.5
    m["hash"] = sha256(m["payload"])
    with pytest.raises(Rejected, match="invalid signature"):
        g.accept(m)


def test_replay_unknown_and_malformed_rejected(pair):
    d, g = pair
    m = d.capture("level", {"m": 2.5}, 0)
    g.accept(copy.deepcopy(m))
    with pytest.raises(Rejected, match="replayed"):
        g.accept(m)
    with pytest.raises(Rejected, match="unknown"):
        g.accept(EdgeDevice("rogue").capture("level", {"m": 1}, 0))
    with pytest.raises(Rejected, match="malformed"):
        g.accept({"payload": {}})


def test_gap_filling():
    out = fill_gaps([None, 1.0, 2.0, None, 4.0, 5.0, None])
    assert out[3] == pytest.approx(3.0, abs=0.05)
    assert out[0] == 1.0 and out[-1] == 5.0
