"""Build data/demo/tiles.npz: the two real radar tiles the demo shows.

Only the few source files are downloaded (a few MB), and their hashes are
checked. Both tiles are from India, so the model never trained on them.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = ROOT / "models" / "demo_tiles.json"
URL = "https://storage.googleapis.com/sen1floods11/v1.1/data/flood_events/HandLabeled/{0}/{1}_{0}.tif"


def main():
    from scripts.prepare_data import RAW, tile_of
    spec = json.loads(SPEC.read_text())
    out = {}
    for name, s in spec["tiles"].items():
        for layer, digest in s["files"].items():
            path = RAW / layer / f"{s['chip']}_{layer}.tif"
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(URL.format(layer, s["chip"]), path)
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise SystemExit(f"{path} does not match its expected hash")
        out[name] = tile_of(s["chip"], s["row"], s["col"])
    (ROOT / "data" / "demo").mkdir(parents=True, exist_ok=True)
    np.savez(ROOT / "data" / "demo" / "tiles.npz", **out)


if __name__ == "__main__":
    main()
