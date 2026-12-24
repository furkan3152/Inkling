"""Paper, cloth and wood for the ticket and its buttons, in the same inks as the room: python art/tiles.py OUT"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from pixels import BAYER


def cloud(w, h, stretch, seed, rounds=4):
    """Noise that repeats without a seam."""
    dice = np.random.default_rng(seed)
    fy, fx = np.fft.fftfreq(h)[:, None] * h * stretch[1], np.fft.fftfreq(w)[None] * w * stretch[0]
    far = np.hypot(fx, fy)
    wave = np.fft.fft2(dice.normal(size=(h, w))) * np.where(far > 0, 1 / np.maximum(far, 1) ** (rounds / 4), 0)
    noise = np.fft.ifft2(wave).real
    noise = noise.argsort(axis=None).argsort().reshape(h, w) / (w * h)
    return noise


def tile(inks, noise, soft=0.9):
    """Noise from 0 to 1 becomes a step between the inks, dithered."""
    h, w = noise.shape
    colours = np.array([[int(ink[i:i + 2], 16) for i in (0, 2, 4)] for ink in inks.split()], dtype=np.uint8)
    dots = np.tile(BAYER, (h // 8, w // 8)) - 0.5
    step = np.clip(np.round(noise * (len(colours) - 1) + dots * soft), 0, len(colours) - 1).astype(int)
    return Image.fromarray(colours[step])


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    wide = (96, 96)
    weave = (np.indices((48, 96)).sum(axis=0) % 4 < 2) * 0.16
    tile("e9d5a5 f1dfb6 f4e5c2 f4e5c2 f8ecd0", cloud(*wide, (1, 1), 1, 1.6) * 0.8 + 0.14).save(out / "paper.png", optimize=True)
    tile("0f3b2c 165039 1d6247 27754f", np.clip(cloud(96, 48, (1, 1), 2, 3) * 0.84 + weave, 0, 1)).save(out / "green.png", optimize=True)
    tile("4a0d18 641320 7c1a26 93262d", np.clip(cloud(96, 48, (1, 1), 3, 3) * 0.84 + weave, 0, 1)).save(out / "red.png", optimize=True)
    tile("0d1a3a 14264e 1b3363 264379", np.clip(cloud(96, 48, (1, 1), 4, 3) * 0.84 + weave, 0, 1)).save(out / "navy.png", optimize=True)
    tile("3a1a0c 54290f 6f3817 87491f", cloud(96, 48, (6, 0.35), 5, 4)).save(out / "wood.png", optimize=True)
    # the torn edge of the ticket: a stair of pixels, cut into the left side or the top
    teeth = np.zeros((6, 6, 4), dtype=np.uint8)
    for y in range(6):
        teeth[y, abs(y - 2.5).__ceil__() * 2 - 1:, 3] = 255
    Image.fromarray(teeth).save(out / "teeth.png", optimize=True)
    Image.fromarray(teeth.transpose(1, 0, 2)).save(out / "teeth-up.png", optimize=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
