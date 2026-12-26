"""Cut the radar chips into 256x256 tiles and save them as data/tiles.npz.

Channels: VV, VH (radar, scaled to 0..1) and permanent water (JRC baseline).
Flood = hand-labelled water that is not permanent water.
"""
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def read(layer, name):
    with rasterio.open(RAW / layer / f"{name}_{layer}.tif") as f:
        return f.read()


def scale(x, lo, hi):
    return np.clip((np.nan_to_num(x, nan=lo) - lo) / (hi - lo), 0, 1)


def image(name):
    s1 = read("S1Hand", name)
    perm = read("JRCWaterHand", name)[0] > 0
    return s1, perm, np.stack([scale(s1[0], -25, 0), scale(s1[1], -32, -5), perm])


def tile_of(name, row, col):
    x = image(name)[2][:, row * 256:row * 256 + 256, col * 256:col * 256 + 256]
    return (x * 255).round().astype(np.uint8)


def main():
    X, Y, region, chip = [], [], [], []
    names = sorted(p.name[:-len("_S1Hand.tif")] for p in (RAW / "S1Hand").glob("*.tif"))
    for name in names:
        (s1, perm, x), label = image(name), read("LabelHand", name)[0]
        valid = (label >= 0) & np.isfinite(s1).all(0)
        y = np.where(valid, ((label == 1) & ~perm).astype(np.uint8), 255)
        for r in (0, 256):
            for c in (0, 256):
                yy = y[r:r + 256, c:c + 256]
                if (yy != 255).mean() < 0.5:
                    continue
                X.append((x[:, r:r + 256, c:c + 256] * 255).round().astype(np.uint8))
                Y.append(yy.astype(np.uint8))
                region.append(name.split("_")[0])
                chip.append(f"{name}_{r // 256}{c // 256}")
    Y = np.stack(Y)
    ok = Y != 255
    frac = ((Y == 1) & ok).sum((1, 2)) / ok.sum((1, 2))
    np.savez(ROOT / "data" / "tiles.npz", X=np.stack(X), Y=Y, frac=frac,
             region=np.array(region), chip=np.array(chip))
    print(f"{len(X)} tiles from {len(names)} chips")
    for r in sorted(set(region)):
        f = frac[np.array(region) == r]
        print(f"  {r:10s} {len(f):4d} tiles  dry(<1%) {(f < .01).sum():4d}  flooded(>8%) {(f > .08).sum():4d}")


if __name__ == "__main__":
    main()
