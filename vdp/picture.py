"""Radar tile, with the CNN's flood map drawn over it, as a data URL."""
import base64
import io

import numpy as np
from PIL import Image


def radar_png(tile, mask) -> str:
    vv, vh = tile[0].astype(float), tile[1].astype(float)
    g = 0.5 * vv + 0.5 * vh
    lo, hi = np.percentile(g, (1, 99))
    g = np.clip((g - lo) / (hi - lo + 1e-6), 0, 1) * 215
    rgb = np.stack([g * .82, g * .93, g], -1)
    perm = tile[2] > 127
    rgb[perm] = rgb[perm] * .45 + np.array([40, 105, 150]) * .55
    rgb[mask] = rgb[mask] * .3 + np.array([255, 122, 60]) * .7
    buf = io.BytesIO()
    Image.fromarray(rgb.astype(np.uint8)).resize((384, 384)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
