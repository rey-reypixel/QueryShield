import pytest

from vdp.contracts import Contract, Oracle, make_stakeholders, rules_proposal
from vdp.crypto import KeyHolder
from vdp.ledger import Consortium, NoConsensus

NAMES = ["A", "B", "C", "D"]


@pytest.fixture
def world():
    tee = KeyHolder("tee")
    people = make_stakeholders(NAMES)
    contract = Contract({p.name: p.public_key for p in people}, 3, tee.public_key)
    return tee, people, contract, Consortium(NAMES, contract.validate)


def score_tx(tee, score, incident="i1"):
    body = {"score": score, "incident": incident, "region": "basin", "time": 0}
    return {"type": "risk_score", "body": body, "signature": tee.sign(body)}


def test_honest_commit(world):
    tee, _, _, net = world
    r = net.submit(score_tx(tee, 90.0))
    assert len(r["block"]["certificate"]) == 4 and net.certificate_ok(r["block"])
    assert all(len(n.chain) == 1 for n in net.nodes)


@pytest.mark.parametrize("fault", ["lie", "silent"])
@pytest.mark.parametrize("who", [0, 2])          # 0 is the primary
def test_one_bad_node_is_outvoted(world, fault, who):
    tee, _, _, net = world
    net.nodes[who].fault = fault
    r = net.submit(score_tx(tee, 90.0))
    assert r["block"]["tx"]["body"]["score"] == 90.0
    assert len(r["block"]["certificate"]) == 3
    assert len(r["rounds"]) == (2 if who == 0 else 1)


def test_two_bad_nodes_stop_the_ledger_instead_of_corrupting_it(world):
    tee, _, _, net = world
    net.nodes[1].fault = net.nodes[2].fault = "lie"
    with pytest.raises(NoConsensus):
        net.submit(score_tx(tee, 90.0))
    assert all(not n.chain for n in net.nodes)


def test_score_not_signed_by_tee_rejected(world):
    _, _, _, net = world
    with pytest.raises(NoConsensus, match="not signed by the AI enclave"):
        net.submit(score_tx(KeyHolder("impostor"), 99.0))


def test_edited_history_detected(world):
    tee, _, _, net = world
    for i in range(4):
        net.submit(score_tx(tee, 50.0 + i))
    n = net.nodes[0]
    n.chain[1]["tx"]["body"]["score"] = 1.0
    assert n.audit() == 1
    from vdp.ledger import block_hash
    n.chain[1]["hash"] = block_hash(n.chain[1])     # a cleverer attacker
    assert n.audit() == 2 and not net.certificate_ok(n.chain[1])
    assert net.nodes[1].audit() is None


def test_thresholds_and_no_double_payment(world):
    tee, _, contract, net = world

    def run(s, i="i1"):
        return [e["action"] for e in contract.execute(net.submit(score_tx(tee, s, i))["block"])]
    assert run(70.0) == []
    assert run(75.0) == ["release_funds"]
    assert run(90.0) == ["send_alert", "open_spillway"]
    assert run(95.0) == []
    assert run(95.0, "i2") == ["release_funds", "send_alert", "open_spillway"]


def test_rules_need_three_signatures(world):
    tee, people, contract, net = world
    new = {"fund_release": 20.0, "evacuate": 85.0}
    for signers in (people[:1], [people[0]] * 3, people[:2] + [KeyHolder("C")]):
        with pytest.raises(NoConsensus, match="required approvals"):
            net.submit(rules_proposal(new, 2, signers))
    contract.execute(net.submit(rules_proposal(new, 2, people[:3]))["block"])
    assert contract.rules == new
    with pytest.raises(NoConsensus, match="stale"):
        net.submit(rules_proposal(new, 2, people[:3]))


def test_oracle_needs_a_quorum_of_node_signatures(world):
    tee, _, contract, net = world
    e = contract.execute(net.submit(score_tx(tee, 75.0))["block"])[0]
    oracle = Oracle(net.keys, net.quorum)
    with pytest.raises(PermissionError):
        oracle.act(e, [net.nodes[0].sign_event(e)] * 3)
    r = oracle.act(e, [n.sign_event(e) for n in net.nodes[:3]])
    assert r["simulated"] and len(oracle.log) == 1
