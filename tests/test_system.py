"""End-to-end scenes with the real trained models."""
import pytest

from run import play
from vdp.scenes import DEMO, SCENES, load_tiles

if not (DEMO / "tiles.npz").exists():
    pytest.skip("run `python run.py --check` once to fetch the demo images", allow_module_level=True)


@pytest.fixture(scope="module")
def parts():
    from vdp.enclave import Enclave
    return Enclave(), load_tiles()


def of(events, kind):
    return [e for e in events if e["t"] == kind]


def test_flood_triggers_each_action_once_and_in_order(parts):
    ev, system = play(*parts, "flood")
    assert [e["action"] for e in of(ev, "action")] == ["release_funds", "send_alert", "open_spillway"]
    assert all(n.audit() is None for n in system.net.nodes)
    assert system.server.connections == 1           # one persistent link throughout


def test_fake_reading_never_reaches_the_model(parts):
    ev, system = play(*parts, "tampered")
    assert len([e for e in of(ev, "reading") if not e["ok"]]) == 1
    assert max(system.level) < 1.0 and not of(ev, "action")


def test_broken_sensor_triggers_nothing(parts):
    ev, _ = play(*parts, "broken")
    assert max(e["score"] for e in of(ev, "score")) < 70 < max(e["sensor_only"] for e in of(ev, "score"))
    assert not of(ev, "action")


def test_liar_is_outvoted(parts):
    ev, _ = play(*parts, "node")
    assert of(ev, "block") and all(b["votes"]["Central Bank"] == "dissent" for b in of(ev, "block"))


def test_lone_rule_change_refused(parts):
    ev, system = play(*parts, "rules")
    assert len(of(ev, "refused")) == 1 and system.contract.rules["fund_release"] == 75.0


def test_history_edit_found(parts):
    h = of(play(*parts, "history")[0], "history")[0]
    assert h["detected_at"] == h["height"] and h["clean_copies"] == 3


@pytest.mark.parametrize("name", ["flood", "broken"])
def test_scores_repeat_exactly(parts, name):
    a, b = ([e["score"] for e in of(play(*parts, name)[0], "score")] for _ in range(2))
    assert a == b and name in SCENES


def test_swapped_image_rejected(parts):
    import base64

    from vdp.crypto import sha256
    from vdp.system import System
    enclave, tiles = parts
    s = System(enclave)
    msg = s.satellite.capture("image", {"tile": "x", "sha256": sha256(tiles["dry"].tobytes())}, 0)
    r = s.link.send({**msg, "image": base64.b64encode(tiles["wet"].tobytes()).decode()})
    assert not r["ok"] and s.image is None
    s.close()
