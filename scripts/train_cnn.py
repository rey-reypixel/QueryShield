"""Train the CNN on real radar images. India is never used here, only for testing."""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torchvision.models import ResNet18_Weights

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vdp.model import SpatialNet, flooded_fraction  # noqa: E402

TEST, VAL = {"India"}, {"Spain", "Nigeria"}
EPOCHS, BATCH = 14, 16


def splits(region):
    test, val = np.isin(region, list(TEST)), np.isin(region, list(VAL))
    return np.where(~test & ~val)[0], np.where(val)[0], np.where(test)[0]


def loss_fn(mask, frac, y, f):
    ok = (y != 255).float()
    t = (y == 1).float()
    bce = (F.binary_cross_entropy_with_logits(mask, t, reduction="none") * ok).sum() / ok.sum()
    p = torch.sigmoid(mask) * ok
    dice = 1 - (2 * (p * t).sum() + 1) / (p.sum() + t.sum() + 1)
    return bce + dice + 5 * F.huber_loss(frac, f, delta=0.1)


@torch.no_grad()
def evaluate(net, X, Y, frac, idx, dev):
    net.eval()
    tp = fp = fn = 0
    pf = []
    for i in range(0, len(idx), 32):
        j = idx[i:i + 32]
        m = net(torch.from_numpy(X[j]).to(dev).float() / 255)[0]
        f = flooded_fraction(m)
        m, y = (m > 0).cpu().numpy(), Y[j]
        tp += (m & (y == 1)).sum()
        fp += (m & (y == 0)).sum()
        fn += (~m & (y == 1)).sum()
        pf.append(f.cpu().numpy())
    pf = np.concatenate(pf)
    wet, dry = pf[frac[idx] > .08], pf[frac[idx] < .01]
    auc = float((wet[:, None] > dry[None]).mean()) if len(wet) and len(dry) else None
    return {"flood_iou": round(float(tp / (tp + fp + fn)), 3),
            "precision": round(float(tp / (tp + fp)), 3), "recall": round(float(tp / (tp + fn)), 3),
            "flooded_vs_dry_auc": round(auc, 3),
            "dry_tiles_misread_pct": round(100 * float((dry > .08).mean()), 1),
            "flooded_tiles_missed_pct": round(100 * float((wet < .08).mean()), 1), "tiles": int(len(idx))}


def main():
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    d = np.load(ROOT / "data" / "tiles.npz")
    X, Y, frac = d["X"], d["Y"], d["frac"].astype(np.float32)
    tr, va, te = splits(d["region"])
    net = SpatialNet(ResNet18_Weights.IMAGENET1K_V1).to(dev)
    opt = torch.optim.AdamW(net.parameters(), 3e-4, weight_decay=1e-2)
    steps = EPOCHS * (len(tr) // BATCH)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 6e-4, total_steps=steps, pct_start=0.15)
    best, out = -1, ROOT / "models" / "cnn.pt"
    out.parent.mkdir(exist_ok=True)
    for ep in range(0 if "--evaluate" in sys.argv else EPOCHS):
        net.train()
        t0, total = time.time(), 0.0
        order = rng.permutation(tr)
        for i in range(len(tr) // BATCH):
            j = order[i * BATCH:(i + 1) * BATCH]
            k, flip = int(rng.integers(4)), rng.random() < 0.5
            x, y = np.rot90(X[j], k, (2, 3)), np.rot90(Y[j], k, (1, 2))
            if flip:
                x, y = x[..., ::-1], y[..., ::-1]
            x = torch.from_numpy(x.copy()).to(dev).float() / 255
            y = torch.from_numpy(y.copy()).to(dev)
            m, v = net(x)
            f = torch.sigmoid(net.fraction(v))[:, 0]
            loss = loss_fn(m, f, y, torch.from_numpy(frac[j]).to(dev))
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            total += loss.item()
        v = evaluate(net, X, Y, frac, va, dev)
        print(f"epoch {ep + 1:2d} loss {total / (len(tr) // BATCH):.3f} val {v} {time.time() - t0:.0f}s", flush=True)
        if v["flood_iou"] > best:
            best = v["flood_iou"]
            torch.save({k: t.half().cpu() if t.is_floating_point() else t.cpu()
                        for k, t in net.state_dict().items()}, out)
    net.load_state_dict({k: t.float() if t.is_floating_point() else t
                         for k, t in torch.load(out, weights_only=True).items()})
    result = {"train_tiles": int(len(tr)), "validation": evaluate(net, X, Y, frac, va, dev),
              "test_india_never_seen": evaluate(net, X, Y, frac, te, dev)}
    (ROOT / "models" / "cnn_metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
