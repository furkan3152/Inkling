"""Turn a rendered picture into pixel art: small grid, dark outlines, few inks, ordered dither.

`python art/pixels.py IN.png OUT.png --view wide|tall`
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

INKS = """
07060d 0f0d1a 191627 262238 3a3350 554a6b 7a6d8c a99db4
060d12 0b1a22 123038 1b4a50 2c6c6c 4d9588 86c2a6 c9ead0
0a1024 13204a 20386f 33599a 5386c4 88b7e2 c6e2f2
170806 2c100a 471c10 672c17 8a4220 b0602f d08848 e9b472 f6d9a4
1d0509 3c0a11 621219 8f1f20 bb352a dc5a3c f28d62
2e1a08 583510 8a5a18 bd8425 e4b03e f8d86c fff3bc
0c1a10 183220 2a5434 4a8050 7fb274
3a3630 6b6457 9c9382 cfc5ad efe6cd
ff3d22 ff8b2e 7dffc8
""".split()

BAYER = np.array([[0, 32, 8, 40, 2, 34, 10, 42], [48, 16, 56, 24, 50, 18, 58, 26], [12, 44, 4, 36, 14, 46, 6, 38], [60, 28, 52, 20, 62, 30, 54, 22],
                  [3, 35, 11, 43, 1, 33, 9, 41], [51, 19, 59, 27, 49, 17, 57, 25], [15, 47, 7, 39, 13, 45, 5, 37], [63, 31, 55, 23, 61, 29, 53, 21]]) / 64 + 1 / 128


def lab(srgb):
    """Colour as the eye measures it (OKLab)."""
    c = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    lms = np.cbrt(c @ np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376], [0.0514459929, 0.1073969566, 0.6299787005]]))
    return lms @ np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662], [-0.0040720468, 0.4505937099, -0.8086757660]])


PALETTE = np.array([[int(ink[i:i + 2], 16) for i in (0, 2, 4)] for ink in INKS], dtype=np.uint8)
SEEN = lab(PALETTE / 255.0) * [1, 1.4, 1.4]


def tone(small, lift=1.0, rich=1.18):
    """A little more contrast and colour than the camera gives."""
    grey = small.mean(axis=2, keepdims=True)
    small = np.clip(grey + (small - grey) * rich, 0, 1) * lift
    return np.clip(small + 0.16 * (small - 0.42) * small * (1 - small) * 4, 0, 1)


def outline(small):
    """Darken where one thing ends and the next begins, brighten edges that face the light."""
    light = small.mean(axis=2)
    pad = np.pad(light, 1, mode="edge")
    around = (pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]) / 4
    detail = (light - around)[..., None]
    return np.clip(small * (1 + np.clip(detail * 5.0, -0.42, 0.5)), 0, 1)


def dither(small):
    """Every pixel is one of two inks. Far-apart pairs are avoided, they look like dirt."""
    h, w, _ = small.shape
    want = (lab(small.reshape(-1, 3)) * [1, 1.4, 1.4])
    out = np.zeros(len(want), dtype=np.uint8)
    threshold = np.tile(BAYER, (h // 8 + 1, w // 8 + 1))[:h, :w].reshape(-1)
    order = np.argsort(((want[:, None] - SEEN[None]) ** 2).sum(-1), axis=1)[:, :7]
    best, pick, mix = np.full(len(want), 9.0), np.zeros((len(want), 2), dtype=int), np.zeros(len(want))
    for i in range(7):
        for j in range(7):
            a, b = SEEN[order[:, i]], SEEN[order[:, j]]
            step = b - a
            size = (step ** 2).sum(-1)
            t = np.clip(((want - a) * step).sum(-1) / np.maximum(size, 1e-9), 0, 0.5) if i != j else np.zeros(len(want))
            miss = ((a + step * t[:, None] - want) ** 2).sum(-1) + size * 0.3 * t
            better = miss < best
            best[better], mix[better] = miss[better], t[better]
            pick[better] = np.stack([order[:, i], order[:, j]], 1)[better]
    # the darker ink always takes the low thresholds, so neighbouring areas share one pattern
    first, second = pick[:, 0], pick[:, 1]
    darker = SEEN[first, 0] <= SEEN[second, 0]
    share = np.where(darker, mix, 1 - mix)
    dark, bright = np.where(darker, first, second), np.where(darker, second, first)
    out = np.where(share > threshold, bright, dark).astype(np.uint8)
    return out.reshape(h, w)


def air(small, view):
    """Lamp haze, and corners that fall into the dark."""
    h, w, _ = small.shape
    y, x = np.mgrid[0:h, 0:w]
    lamp, reach = ((0.06 * w, 0.66 * h), 0.3 * w) if view == "wide" else ((-0.06 * w, 0.56 * h), 0.4 * w)
    haze = np.exp(-(((x - lamp[0]) ** 2 + (y - lamp[1]) ** 2) / reach ** 2))[..., None]
    small = np.clip(small + haze * np.array([0.2, 0.1, 0.02]) * (1 - small), 0, 1)
    middle = (0.4 * w, 0.5 * h) if view == "wide" else (0.5 * w, 0.55 * h)
    far = np.hypot((x - middle[0]) / (0.72 * w), (y - middle[1]) / (0.72 * h))
    return small * np.clip(1.12 - np.clip(far - 0.45, 0, 1) * 0.75, 0.35, 1)[..., None]


def convert(picture, size, view="wide", **looks):
    small = np.asarray(picture.convert("RGB").resize(size, Image.Resampling.BOX), dtype=float) / 255
    return dither(air(outline(tone(small, **looks)), view))


def save(inks, path):
    sheet = Image.fromarray(inks, "P")
    sheet.putpalette(PALETTE.tobytes())
    sheet.save(path, optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("picture", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--view", choices=("wide", "tall"), default="wide")
    options = parser.parse_args()
    save(convert(Image.open(options.picture), {"wide": (480, 270), "tall": (240, 280)}[options.view], options.view), options.out)
