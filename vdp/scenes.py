"""The demo scenes. Each is a generator of events, repeatable by fixed seeds."""
import json
from pathlib import Path

import numpy as np

from .river import WINDOW, simulate

DEMO = Path(__file__).resolve().parents[1] / "data" / "demo"
BATCH = 3               # samples per message: one signed message every 30 minutes


def load_tiles():
    z = np.load(DEMO / "tiles.npz")
    return {k: z[k] for k in ("dry", "wet")}


def say(text, sub="", **kw):
    return {"t": "say", "text": text, "sub": sub, **kw}


def _history(sys, ep, tile, image_time, name):
    """Fill the first 12 hours quickly, so the model has a full window."""
    yield from sys.send_image(tile, image_time, name)
    for i in range(0, WINDOW, BATCH):
        yield from sys.send_reading(ep["level"][i:i + BATCH], ep["moisture"][i:i + BATCH],
                                    (i + BATCH) / 6)
    yield {"t": "warm"}


def _play(sys, ep, incident, start=WINDOW, stop=None, images=()):
    images = dict(images)
    for i in range(start, stop or len(ep["level"]), BATCH):
        now = (i + BATCH) / 6
        if i in images:
            yield from sys.send_image(*images[i])
        yield from sys.send_reading(ep["level"][i:i + BATCH], ep["moisture"][i:i + BATCH], now)
        yield from sys.predict_and_act(now, incident)


def flood(sys, tiles):
    yield say("A real flood", "The river rises. Watch the score cross 70, then 85.")
    ep = simulate(np.random.default_rng(13), "flood", peak=1.35, onset=70, rise=40,
                  local_rain=False, length=WINDOW + 36)
    yield from _history(sys, ep, tiles["dry"], WINDOW / 6, "before")
    yield from _play(sys, ep, "flood-1",
                     images=[(WINDOW + 18, (tiles["wet"], (WINDOW + 18) / 6, "during"))])
    yield say("Verified, predicted, recorded and acted on", "No manual step in between.")


def tampered(sys, tiles):
    yield say("Someone fakes a reading", "One value is changed after the gauge signed it.")
    ep = simulate(np.random.default_rng(21), "calm", local_rain=False, length=WINDOW + 9)
    yield from _history(sys, ep, tiles["dry"], 9.0, "calm")
    yield from _play(sys, ep, "tamper-1", stop=WINDOW + 3)

    def fake(msg):
        msg["payload"]["data"]["level"][-1] = 1.45
    i = WINDOW + 3
    yield from sys.send_reading(ep["level"][i:i + 3], ep["moisture"][i:i + 3], (i + 3) / 6, fake)
    yield say("Rejected at the gateway", "The AI never saw the fake value, so nothing was triggered.")


def broken_sensor(sys, tiles):
    """Of 100 random slow failures, this seed is the middle case among those where
    the sensor alone would have crossed 70. The closing caption gives the real rates."""
    yield say("The river gauge breaks", "Its readings are genuine and signed, but wrong: it reports a flood.")
    ep = simulate(np.random.default_rng(173), "calm", "ramp", length=WINDOW + 36,
                  fault_start=WINDOW - 6)
    yield from _history(sys, ep, tiles["dry"], WINDOW / 6, "calm")
    top = {"score": 0, "sensor_only": 0}
    for e in _play(sys, ep, "broken-1",
                   images=[(WINDOW + 18, (tiles["dry"], (WINDOW + 18) / 6, "latest"))]):
        if e["t"] == "score":
            top = {k: max(top[k], e[k]) for k in top}
        yield e
    r = metrics()["fusion"]["test_india"]
    alone, both = (round(r[m]["whole_event"]["false_alarm_pct"]) for m in ("sensor_only", "fusion"))
    yield say(f"Peak score {top['score']}. The sensor alone would have reached {top['sensor_only']}",
              f"It does not always work: over {int(r['fusion']['whole_event']['no_flood']):,} such failures, "
              f"false alarms fell from {alone}% to {both}%.", hold=6500)


def dishonest_node(sys, tiles):
    yield say("One ledger node lies", "The Central Bank node is compromised and votes for a forged record.")
    ep = simulate(np.random.default_rng(11), "flood", peak=1.35, onset=50, rise=30,
                  local_rain=True, length=WINDOW + 9)
    yield from _history(sys, ep, tiles["wet"], 11.0, "during")
    sys.net.nodes[3].fault = "lie"
    yield {"t": "fault", "node": sys.net.nodes[3].name}
    yield from _play(sys, ep, "node-1")
    yield say("Outvoted 3 to 1", "Four nodes tolerate one dishonest member. Two would halt the ledger, not corrupt it.")


def lone_rule_change(sys, tiles):
    yield say("One person tries to lower the payout threshold", "From 70 to 20, acting alone.")
    yield {"t": "rules", **sys.contract.rules, "version": sys.contract.rules_version}
    yield from sys.propose_rules({"fund_release": 20.0}, 1)
    yield say("Refused", "Changing a rule needs three of the four stakeholders.")
    yield from sys.propose_rules({"fund_release": 75.0}, 3)
    yield say("With three signatures, the change goes through", "It is recorded on the ledger like everything else.")


def edited_history(sys, tiles):
    yield say("Someone rewrites the past", "They have full access to one node and edit an old score.")
    ep = simulate(np.random.default_rng(21), "calm", local_rain=False, length=WINDOW + 15)
    yield from _history(sys, ep, tiles["dry"], 9.0, "calm")
    yield from _play(sys, ep, "history-1")
    yield from sys.edit_history(1, 2, 96.0)
    yield say("The chain breaks at that block", "The other three copies are intact and still agree.")


SCENES = {
    "flood": ("Real flood", "1, 6, 9, 10", flood),
    "tampered": ("Faked reading", "1, 3, 4", tampered),
    "broken": ("Broken sensor", "6, 7", broken_sensor),
    "node": ("Dishonest node", "8", dishonest_node),
    "rules": ("Lone rule change", "1, 9", lone_rule_change),
    "history": ("Edited history", "1, 8", edited_history),
}


def metrics():
    m = Path(__file__).resolve().parents[1] / "models"
    return {p.stem.replace("_metrics", ""): json.loads(p.read_text()) for p in m.glob("*_metrics.json")}
