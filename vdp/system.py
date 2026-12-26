"""The whole system (100), wired together. Each step yields events for the screen."""
import base64

import numpy as np

from .contracts import Contract, Oracle, make_stakeholders, rules_proposal
from .crypto import sha256
from .edge import EdgeDevice, IngestionGateway, Rejected, fill_gaps
from .ledger import Consortium, NoConsensus
from .picture import radar_png
from .river import WINDOW
from .transport import SecureClient, SecureServer

NODES = ["Disaster Authority", "Met Department", "Water Commission", "Central Bank"]
REGION = "Demo Basin"


class System:
    def __init__(self, enclave):
        self.enclave = enclave
        self.gauge, self.satellite = EdgeDevice("river-gauge-1"), EdgeDevice("satellite-feed")
        self.gateway = IngestionGateway()
        self.gateway.register(self.gauge)
        self.gateway.register(self.satellite)
        self.people = make_stakeholders(NODES)
        self.contract = Contract({p.name: p.public_key for p in self.people}, 3,
                                 enclave.public_key)
        self.net = Consortium(NODES, self.contract.validate)
        self.oracle = Oracle(self.net.keys, self.net.quorum)
        self.level, self.moisture, self.evidence = [], [], []
        self.image, self.image_time = None, 0.0
        self.server = SecureServer(self._receive)
        self.link = SecureClient(self.server)         # the one persistent connection (150)

    def close(self):
        self.link.close()
        self.server.close()

    # ---- 110 to 120: the gateway end of the TLS link ----
    def _receive(self, msg):
        try:
            p = self.gateway.accept(msg)
            if p["kind"] == "image":
                raw = base64.b64decode(msg["image"])
                if sha256(raw) != p["data"]["sha256"]:
                    raise Rejected("image does not match its signed hash")
                tile = np.frombuffer(raw, np.uint8).reshape(3, 256, 256)
                self.image, self.image_time = self.enclave.read_image(tile), p["time"]
            else:
                self.level = (self.level + p["data"]["level"])[-WINDOW:]
                self.moisture = (self.moisture + p["data"]["moisture"])[-WINDOW:]
        except Rejected as e:
            return {"ok": False, "reason": str(e)}
        self.evidence = (self.evidence + [msg["hash"]])[-2:]
        return {"ok": True}

    # ---- steps, each yielding events ----
    def send_image(self, tile, time, name):
        raw = tile.tobytes()
        msg = self.satellite.capture("image", {"tile": name, "sha256": sha256(raw)}, time)
        r = self.link.send({**msg, "image": base64.b64encode(raw).decode()})
        yield {"t": "image", "time": time, "ok": r["ok"], "hash": msg["hash"],
               "png": radar_png(tile, self.image["mask"]),
               "flooded_pct": round(100 * float(self.image["mask"].mean()), 1)}

    def send_reading(self, level, moisture, time, tamper=None):
        msg = self.gauge.capture("river", {"level": fill_gaps(level) if None in level else
                                           [round(float(x), 5) for x in level],
                                           "moisture": [round(float(x), 5) for x in moisture]}, time)
        shown = msg["payload"]["data"]["level"][-1]
        if tamper:
            before = shown
            tamper(msg)
            shown = msg["payload"]["data"]["level"][-1]
            yield {"t": "tamper", "before": before, "after": shown}
        r = self.link.send(msg)
        yield {"t": "reading", "time": time, "level": [round(float(x), 4) for x in msg["payload"]["data"]["level"]],
               "ok": r["ok"], "reason": r.get("reason"), "hash": msg["hash"],
               "signature": msg["signature"]}
        return r["ok"]

    def predict_and_act(self, time, incident):
        if len(self.level) < WINDOW or self.image is None:
            return
        age = time - self.image_time
        s = self.enclave.score(self.level, self.moisture, self.image, age)
        tx = self.enclave.sign_score(s["fused"], incident, REGION, time, list(self.evidence))
        yield {"t": "score", "time": time, "score": s["fused"], "sensor_only": s["sensor_only"],
               "image_age_h": round(age, 1), "signature": tx["signature"],
               "model": self.enclave.model_hash}
        yield from self.commit(tx)

    def commit(self, tx):
        try:
            r = self.net.submit(tx)
        except NoConsensus as e:
            yield {"t": "refused", "reason": str(e), "kind": tx["type"]}
            return
        yield {"t": "block", **self.describe(r)}
        for event in self.contract.execute(r["block"]):
            signed = [n.sign_event(event) for n in self.net.nodes if n.fault is None]
            yield {"t": "action", "score": event["score"], "threshold": event["threshold"],
                   **self.oracle.act(event, signed)}
        if tx["type"] == "set_rules":
            yield {"t": "rules", **self.contract.rules, "version": self.contract.rules_version}

    def describe(self, r):
        b, last = r["block"], r["rounds"][-1]
        votes = {n.name: "silent" for n in self.net.nodes}
        votes.update({v["node"]: "agree" for v in last["commit"]["agree"]})
        votes.update({n: "dissent" for n in last["commit"]["dissent"]})
        return {"height": b["height"], "hash": b["hash"], "previous": b["previous"],
                "score": b["tx"]["body"].get("score"), "kind": b["tx"]["type"],
                "primary": last["primary"], "votes": votes, "quorum": self.net.quorum,
                "view_changes": len(r["rounds"]) - 1}

    def propose_rules(self, rules, how_many):
        body = {**self.contract.rules, **rules}
        names = [p.name for p in self.people[:how_many]]
        yield {"t": "proposal", "rules": body, "signers": names,
               "needed": self.contract.approvals_needed}
        yield from self.commit(rules_proposal(body, self.contract.rules_version + 1,
                                              self.people[:how_many]))

    def edit_history(self, node_index, height, score):
        """An attacker with full access to one node rewrites an old record."""
        node = self.net.nodes[node_index]
        block = node.chain[height]
        before = block["tx"]["body"]["score"]
        block["tx"]["body"]["score"] = score
        bad = node.audit()
        others = sum(n.audit() is None and n.head == self.net.nodes[(node_index + 1) % 4].head
                     for n in self.net.nodes if n is not node)
        yield {"t": "history", "node": node.name, "height": height, "before": before,
               "after": score, "detected_at": bad, "clean_copies": others}
