"""Download the hand-labelled part of Sen1Floods11 (about 735 MB) into data/raw.

Bonafilia et al., "Sen1Floods11", CVPR Workshops 2020. The images are not
redistributed in this repository. Re-running skips files already present.
"""
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BUCKET = "sen1floods11"
PREFIX = "v1.1/data/flood_events/HandLabeled/"
LAYERS = ("S1Hand", "LabelHand", "JRCWaterHand")
OUT = Path(__file__).resolve().parents[1] / "data" / "raw"


def listing(layer):
    q = urllib.parse.urlencode({"prefix": f"{PREFIX}{layer}/", "maxResults": 1000,
                                "fields": "items(name,size)"})
    url = f"https://storage.googleapis.com/storage/v1/b/{BUCKET}/o?{q}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return [(i["name"], int(i["size"])) for i in json.load(r)["items"]
                if i["name"].endswith(".tif")]


def fetch(item):
    name, size = item
    dst = OUT / name[len(PREFIX):]
    if dst.exists() and dst.stat().st_size == size:
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".part")
    url = f"https://storage.googleapis.com/{BUCKET}/{urllib.parse.quote(name)}"
    for attempt in range(4):
        try:
            urllib.request.urlretrieve(url, tmp)
            if tmp.stat().st_size == size:
                tmp.rename(dst)
                return size
        except OSError as e:
            err = e
    raise RuntimeError(f"could not download {name}: {err}")


if __name__ == "__main__":
    items = [i for layer in LAYERS for i in listing(layer)]
    print(f"{len(items)} files, {sum(s for _, s in items) / 1e6:.0f} MB", flush=True)
    with ThreadPoolExecutor(8) as pool:
        done = sum(pool.map(fetch, items))
    print(f"downloaded {done / 1e6:.0f} MB to {OUT}")
    sys.exit(0)
