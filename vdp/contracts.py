"""Automated response (140): smart contract (141), oracle (139) and actuators."""
from .crypto import KeyHolder, sha256, verify

DEFAULT_RULES = {"fund_release": 70.0, "evacuate": 85.0}


class Contract:
    """Actuation chaincode (137, 141). Deterministic: ledger state in, events out."""

    def __init__(self, stakeholders: dict, approvals_needed: int, tee_key: str):
        self.stakeholders = stakeholders      # name -> public key
        self.approvals_needed = approvals_needed
        self.tee_key = tee_key
        self.rules = dict(DEFAULT_RULES)
        self.rules_version = 1
        self.done = set()                     # (incident, action), so nothing fires twice

    def validate(self, tx: dict):
        """Checks every node runs before voting. Returns a reason, or None if valid."""
        if tx.get("type") == "risk_score":
            body = tx["body"]
            if not verify(self.tee_key, body, tx["signature"]):
                return "score was not signed by the AI enclave"
            if not 0 <= body["score"] <= 100:
                return "score out of range"
            return None
        if tx.get("type") == "set_rules":
            body = tx["body"]
            if body["version"] != self.rules_version + 1:
                return "stale rules version"
            if set(body["rules"]) != set(self.rules) or not all(
                    0 < v <= 100 for v in body["rules"].values()):
                return "invalid rules"
            signers = {a["name"] for a in tx["approvals"] if a["name"] in self.stakeholders
                       and verify(self.stakeholders[a["name"]], body, a["signature"])}
            if len(signers) < self.approvals_needed:
                return (f"{len(signers)} of {self.approvals_needed} "
                        "required approvals")
            return None
        return "unknown transaction type"

    def execute(self, block: dict) -> list:
        tx = block["tx"]
        if tx["type"] == "set_rules":
            self.rules = dict(tx["body"]["rules"])
            self.rules_version = tx["body"]["version"]
            return []
        body, events = tx["body"], []
        for rule, actions in (("fund_release", ["release_funds"]),
                              ("evacuate", ["send_alert", "open_spillway"])):
            if body["score"] > self.rules[rule]:
                for action in actions:
                    if (body["incident"], action) not in self.done:
                        self.done.add((body["incident"], action))
                        events.append({"action": action, "incident": body["incident"],
                                       "region": body["region"], "score": body["score"],
                                       "threshold": self.rules[rule], "block": block["hash"]})
        return events


class Oracle:
    """Off-chain gateway (139). Acts only on events a quorum of nodes signed.

    SIMULATED: the SMS, bank and spillway calls are recorded, never sent.
    """

    PAYEE = "Municipal Relief Account (mock)"
    AMOUNT_INR = 5_000_000

    def __init__(self, node_keys: dict, quorum: int):
        self.node_keys, self.quorum = node_keys, quorum
        self.log = []

    def act(self, event: dict, signatures: list) -> dict:
        good = {s["node"] for s in signatures if s["node"] in self.node_keys
                and verify(self.node_keys[s["node"]], event, s["signature"])}
        if len(good) < self.quorum:
            raise PermissionError(f"event signed by {len(good)} nodes, {self.quorum} needed")
        detail = {
            "send_alert": f"Evacuation SMS to phones in {event['region']}",
            "open_spillway": "Open command to spillway gate 1",
            "release_funds": f"INR {self.AMOUNT_INR:,} to {self.PAYEE}",
        }[event["action"]]
        record = {"action": event["action"], "detail": detail, "simulated": True,
                  "reference": sha256(event)[:12], "signed_by": sorted(good)}
        self.log.append(record)
        return record


def rules_proposal(rules: dict, version: int, signers) -> dict:
    body = {"rules": rules, "version": version}
    return {"type": "set_rules", "body": body,
            "approvals": [{"name": k.name, "signature": k.sign(body)} for k in signers]}


def make_stakeholders(names) -> list:
    return [KeyHolder(n) for n in names]
