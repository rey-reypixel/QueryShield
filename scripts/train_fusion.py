"""Train the LSTM and fusion layer, then measure what the satellite adds.

Rivers, faults and the river/image pairing are simulated. The images are real.
Design choices were made on the validation regions (Spain, Nigeria). India is
scored only with --final. Both models get the same rivers, training time and
three random seeds, and the reported numbers are averages over the seeds.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.train_cnn import splits  # noqa: E402
from vdp.model import MAX_AGE_H, RiskNet, SpatialNet, flooded_fraction, river_tensor  # noqa: E402
from vdp.river import FAULTS, UPSTREAM_LEAD, WINDOW, satellite_sees_flood, simulate  # noqa: E402

N_TRAIN, N_TEST, EPOCHS, TUNE, BATCH, SEEDS = 32000, 20000, 40, 10, 256, (0, 1, 2)
AGES = ((0, 3), (3, 6), (6, 12), (12, 72))


def load_cnn():
    net = SpatialNet()
    state = torch.load(ROOT / "models" / "cnn.pt", weights_only=True)
    net.load_state_dict({k: t.float() if t.is_floating_point() else t for k, t in state.items()})
    return net.eval()


@torch.no_grad()
def image_fractions(net, X, dev):
    out = [net(torch.from_numpy(X[i:i + 32]).to(dev).float() / 255) for i in range(0, len(X), 32)]
    return torch.cat([flooded_fraction(m) for m, _ in out]).cpu()


def episodes(seed, n, frac, pool):
    """n labelled episodes, each paired with a tile index from pool.

    Half the images are under 4 h old. Results are always split by image age, so
    this mix cannot flatter them.
    """
    rng = np.random.default_rng(seed)
    dry, wet = pool[frac[pool] < .01], pool[frac[pool] > .08]
    rows = {k: [] for k in ("level", "moist", "tile", "age", "risk", "peak", "fault")}
    for _ in range(n):
        kind = rng.choice(["calm", "rain", "flood"], p=[.35, .25, .4])
        fault = rng.choice(FAULTS, p=[.5, .1, .1, .2, .1])
        e = simulate(rng, kind, fault)
        u = rng.random()
        age = rng.uniform(*((0, 4) if u < .5 else (4, 12) if u < .75 else (12, MAX_AGE_H)))
        sees = satellite_sees_flood(rng, e["truth"], age)
        for k, v in (("level", e["level"]), ("moist", e["moisture"]), ("age", age),
                     ("tile", rng.choice(wet if sees else dry)), ("risk", e["risk"]),
                     ("peak", e["peak"]), ("fault", fault)):
            rows[k].append(v)
    return {k: np.array(v) for k, v in rows.items()}


def tensors(e, fr):
    t = torch.from_numpy(e["tile"])
    return (river_tensor(e["level"], e["moist"]), fr[t],
            torch.tensor(e["age"], dtype=torch.float32), torch.tensor(e["risk"], dtype=torch.float32))


def fit(net, data, epochs, rates):
    """Huber loss with AdamW. rates: learning rate for (LSTM, dense layers)."""
    n = len(data[0])
    opt = torch.optim.AdamW([{"params": net.temporal.parameters(), "lr": rates[0]},
                             {"params": net.dense.parameters(), "lr": rates[1]}], weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, rates, total_steps=epochs * (n // BATCH))
    net.train()
    for _ in range(epochs):
        order = torch.randperm(n)
        for i in range(n // BATCH):
            b = [d[order[i * BATCH:(i + 1) * BATCH]] for d in data]
            loss = F.huber_loss(net(*b[:3]), b[3], delta=10.0)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
    return net.eval()


def score_all(s, e):
    """AUC is threshold-free: 0.5 is guessing, 1.0 is perfect separation."""
    flood = e["peak"] >= 1.0
    critical = np.median(e["level"][:, -3:], 1) > 1.0        # the gauge says "flood now"

    def part(keep):
        a, b = s[keep & flood], s[keep & ~flood]
        return {"auc": float((a[:, None] > b[None]).mean()),
                "false_alarm_pct": float(100 * (b > 70).mean()),
                "floods_caught_pct": float(100 * (a > 70).mean()),
                # Each model's own threshold set to catch 75% of floods, then compared.
                "false_alarm_pct_at_75_caught": float(100 * (b > np.quantile(a, .25)).mean()),
                "false_evacuation_pct": float(100 * (b > 85).mean()),
                "floods": int(len(a)), "no_flood": int(len(b))}
    out = {"all": part(np.ones(len(s), bool)), "critical_all_ages": part(critical)}
    for lo, hi in AGES:
        out[f"critical_{lo}_{hi}h"] = part(critical & (e["age"] >= lo) & (e["age"] < hi))
    return out


def tracked_events(seed, n, frac, pool, start=66, hours=8, refresh_h=3):
    """Follow whole events, as the live system does: n real floods and n gauges
    that fail in the same slow way, scored every 30 minutes for 8 hours, with a
    new satellite image every 3 hours."""
    rng = np.random.default_rng(seed)
    dry, wet = pool[frac[pool] < .01], pool[frac[pool] > .08]
    rows = {k: [] for k in ("level", "moist", "tile", "age", "risk")}
    for real in [True] * n + [False] * n:
        kw = {"onset": start} if real else {"fault": "ramp", "fault_start": start}
        e = simulate(rng, "flood" if real else "calm", length=WINDOW + hours * 6, **kw)
        for i in range(0, hours * 6, 3):
            now = WINDOW + i
            taken = WINDOW + i // (refresh_h * 6) * refresh_h * 6
            if now == taken:
                r = e["truth"][min(taken + UPSTREAM_LEAD, len(e["truth"]) - 1)]
                tile = rng.choice(wet if rng.random() < np.clip((r - .75) / .25, 0, 1) else dry)
            for k, v in (("level", e["level"][now - WINDOW:now]), ("tile", tile),
                         ("moist", e["moisture"][now - WINDOW:now]),
                         ("age", (now - taken) / 6), ("risk", 0.0)):
                rows[k].append(v)
    return {k: np.array(v) for k, v in rows.items()} | {"n": n}


def score_events(s, e):
    top = s.reshape(2 * e["n"], -1).max(1)
    real, fake = top[:e["n"]], top[e["n"]:]
    return {"auc": float((real[:, None] > fake[None]).mean()),
            "floods_caught_pct": float(100 * (real > 70).mean()),
            "false_alarm_pct": float(100 * (fake > 70).mean()),
            "false_evacuation_pct": float(100 * (fake > 85).mean()),
            "false_alarm_pct_at_75_caught": float(100 * (fake > np.quantile(real, .25)).mean()),
            "floods": e["n"], "no_flood": e["n"]}


def job(args):
    """Train the river model, then give both versions the same extra tuning.
    Fusion starts from the trained river LSTM, so it only has to learn the image."""
    seed, train, tests = args
    torch.set_num_threads(3)
    torch.manual_seed(seed)
    alone = fit(RiskNet(False), train, EPOCHS, [4e-3, 4e-3])
    fused = RiskNet(True)
    fused.temporal.load_state_dict(alone.temporal.state_dict())
    out = []
    for net in (alone, fused):
        fit(net, train, TUNE, [3e-4, 2e-3])
        with torch.no_grad():
            out.append((net.state_dict(), [net(*t[:3]).numpy() for t in tests]))
    return out


def average(rows):
    return {part: {k: round(float(np.mean([r[part][k] for r in rows])), 3) for k in rows[0][part]}
            | {"auc_by_seed": [round(r[part]["auc"], 3) for r in rows]} for part in rows[0]}


def main():
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    d = np.load(ROOT / "data" / "tiles.npz")
    frac = d["frac"]
    tr, va, te = splits(d["region"])
    fr = image_fractions(load_cnn().to(dev), d["X"], dev)
    train = tensors(episodes(1, N_TRAIN, frac, tr), fr)
    sets = {"validation": episodes(3, N_TEST, frac, va)}
    if "--final" in sys.argv:
        sets["test_india"] = episodes(2, N_TEST, frac, te)
    events = {k: tracked_events(7, 1000, frac, te if k == "test_india" else va) for k in sets}
    tests = [tensors(e, fr) for e in (*sets.values(), *events.values())]
    with ProcessPoolExecutor(len(SEEDS)) as pool:
        by_seed = list(pool.map(job, [(seed, train, tests) for seed in SEEDS]))
    result = {"note": "rivers, faults and pairing simulated; images real. Averages over "
              f"{len(SEEDS)} seeds. critical = the gauge already reads above bankfull"}
    for i, (name, e) in enumerate(sets.items()):
        result[name] = {}
        for k, model in enumerate(("sensor_only", "fusion")):
            result[name][model] = average([
                score_all(run[k][1][i], e)
                | {"whole_event": score_events(run[k][1][len(sets) + i], events[name])}
                for run in by_seed])
        print(name)
        for part in result[name]["fusion"]:
            for model in ("sensor_only", "fusion"):
                r = result[name][model][part]
                print(f"  {part:18s} {model:11s} AUC {r['auc']:.3f} {r['auc_by_seed']} false alarms "
                      f"{r['false_alarm_pct']:5.1f}  caught {r['floods_caught_pct']:5.1f}  FA@75 {r['false_alarm_pct_at_75_caught']:5.1f}")
    for k, name in enumerate(("sensor_only", "fusion")):
        torch.save(by_seed[0][k][0], ROOT / "models" / f"{name}.pt")      # seed 0
    if "--final" in sys.argv:
        (ROOT / "models" / "fusion_metrics.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
