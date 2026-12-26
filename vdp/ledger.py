"""Distributed ledger (130): consortium nodes (131) running pBFT (133).

The nodes are objects in one process and the network is a function call. The
protocol itself is real: three phases, a signed vote per phase, a 2f+1 quorum
and a view change when the primary misbehaves.
"""
import copy

from .crypto import KeyHolder, sha256, verify

GENESIS = "0" * 64


class NoConsensus(Exception):
    pass


def block_hash(block: dict) -> str:
    return sha256({k: block[k] for k in ("height", "previous", "view", "tx")})


class Node:
    """One tier-1 validator with its own key and its own copy of the chain."""

    def __init__(self, name: str, validate):
        self.name = name
        self._key = KeyHolder(name)
        self.public_key = self._key.public_key
        self.validate = validate          # transaction validation module (134)
        self.chain = []
        self.fault = None                 # None, "lie" or "silent"

    @property
    def head(self) -> str:
        return self.chain[-1]["hash"] if self.chain else GENESIS

    def propose(self, tx: dict, view: int) -> dict:
        """Block formation module (135)."""
        if self.fault == "lie":
            tx = _forge(tx)
        block = {"height": len(self.chain), "previous": self.head, "view": view, "tx": tx}
        block["hash"] = block_hash(block)
        return block

    def check(self, block: dict):
        """Return None if the block is acceptable, else the reason it is not."""
        if block["hash"] != block_hash(block):
            return "block hash is wrong"
        if block["height"] != len(self.chain) or block["previous"] != self.head:
            return "does not extend my chain"
        return self.validate(block["tx"])

    def vote(self, phase: str, view: int, digest: str):
        if self.fault == "silent":
            return None
        if self.fault == "lie":
            digest = sha256("forged:" + digest)
        body = {"phase": phase, "view": view, "digest": digest, "node": self.name}
        return {**body, "signature": self._key.sign(body)}

    def sign_event(self, event: dict) -> dict:
        return {"node": self.name, "signature": self._key.sign(event)}

    def audit(self):
        """Walk the hash chain (136). Return the first bad height, or None."""
        previous = GENESIS
        for i, b in enumerate(self.chain):
            if b["height"] != i or b["previous"] != previous or b["hash"] != block_hash(b):
                return i
            previous = b["hash"]
        return None


def _forge(tx: dict) -> dict:
    tx = copy.deepcopy(tx)
    if "score" in tx.get("body", {}):
        tx["body"]["score"] = 5.0
    else:
        tx["forged"] = True
    return tx


class Consortium:
    def __init__(self, names, validate):
        if len(names) < 4:
            raise ValueError("pBFT needs at least 4 nodes to tolerate 1 fault")
        self.nodes = [Node(n, validate) for n in names]
        self.f = (len(names) - 1) // 3
        self.quorum = len(names) - self.f
        self.keys = {n.name: n.public_key for n in self.nodes}
        self.view = 0

    def _phase(self, phase: str, digest: str, voters) -> dict:
        """Collect one signed vote per node and count those for this digest."""
        votes = []
        for node in voters:
            v = node.vote(phase, self.view, digest)
            if v is None:
                continue
            body = {k: v[k] for k in ("phase", "view", "digest", "node")}
            if verify(self.keys[v["node"]], body, v["signature"]):
                votes.append(v)
        agree = [v for v in votes if v["digest"] == digest]
        return {"phase": phase, "agree": agree,
                "dissent": [v["node"] for v in votes if v["digest"] != digest],
                "silent": [n.name for n in voters if n.name not in {v["node"] for v in votes}],
                "reached": len(agree) >= self.quorum}

    def submit(self, tx: dict) -> dict:
        """Run pre-prepare, prepare and commit. Raises NoConsensus on failure."""
        rounds, reason = [], None
        for _ in range(self.f + 1):
            primary = self.nodes[self.view % len(self.nodes)]
            entry = {"view": self.view, "primary": primary.name}
            rounds.append(entry)
            if primary.fault == "silent":
                entry["failed"] = "primary did not propose"
            else:
                block = primary.propose(tx, self.view)
                verdicts = {n.name: n.check(block) for n in self.nodes}
                honest = [n for n in self.nodes if verdicts[n.name] is None or n.fault]
                entry["prepare"] = prep = self._phase("prepare", block["hash"], honest)
                if prep["reached"]:
                    entry["commit"] = com = self._phase("commit", block["hash"], honest)
                    if com["reached"]:
                        cert = [{"node": v["node"], "signature": v["signature"]}
                                for v in com["agree"]]
                        block["certificate"] = cert
                        for n in self.nodes:
                            if n.fault is None and verdicts[n.name] is None:
                                n.chain.append(copy.deepcopy(block))
                        return {"block": block, "rounds": rounds}
                reason = next((r for r in verdicts.values() if r), "no quorum")
                entry["failed"] = reason
            self.view += 1                # view change: next node leads
        raise NoConsensus(reason or "no quorum")

    def certificate_ok(self, block: dict) -> bool:
        good = set()
        for c in block.get("certificate", []):
            body = {"phase": "commit", "view": block["view"], "digest": block["hash"],
                    "node": c["node"]}
            if c["node"] in self.keys and verify(self.keys[c["node"]], body, c["signature"]):
                good.add(c["node"])
        return block["hash"] == block_hash(block) and len(good) >= self.quorum
