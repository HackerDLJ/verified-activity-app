"""Render the keycap in the footer: a real 3D shape, lit from the upper left. Needs numpy and Pillow.

python tools/keycap.py public/art/key.webp
"""

import sys

import numpy as np
from PIL import Image

SIZE, FINE = 216, 4                     # pixels saved, and how much finer the shape is worked out
TOP, HEIGHT = .775, .50                 # how much of the width the flat top takes, and how tall the cap is


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def keycap(colour, size=SIZE):
    n = size * FINE
    line = (np.arange(n) + .5) / n * 2 - 1
    x, y = np.meshgrid(line, line)
    x, y = x / .992, y / .992

    def ring(p):
        return (np.abs(x) ** p + np.abs(y) ** p) ** (1 / p)
    top, edge = ring(4.4) / TOP, ring(7)                                   # rounder on top, squarer at the bottom
    slope = np.clip((top - 1) / np.maximum(top - 1 + (1 - edge) / TOP, 1e-6), 0, 1) * (top > 1)
    dish = .035 * np.clip(top, 0, 1) ** 2                                   # fingertips sit in a shallow bowl
    high = HEIGHT + dish - (HEIGHT * .93) * slope ** 1.12
    for _ in range(3):                                                      # soften the shoulder, as moulded plastic is
        k = max(1, int(n * .0055))
        for axis in (0, 1):
            wide = [(k + 1, k) if a == axis else (0, 0) for a in (0, 1)]
            total, w = np.cumsum(np.pad(high, wide, mode="edge"), axis=axis), 2 * k + 1
            high = (np.take(total, range(w, n + w), axis) - np.take(total, range(n), axis)) / w
    gy, gx = np.gradient(high, 2 / n)
    normal = np.stack([-gx, -gy, np.ones_like(gx)])
    normal /= np.linalg.norm(normal, axis=0)

    def light(*way):
        way = np.array(way, float) / np.linalg.norm(way)
        return np.clip(np.tensordot(way, normal, 1), 0, 1), way
    main, way = light(-.62, -.80, .62)
    fill, _ = light(-.9, .25, .7)
    bounce, _ = light(.6, .9, .25)
    half = way + np.array([0, 0, 1])
    half /= np.linalg.norm(half)
    shine = np.clip(np.tensordot(half, normal, 1), 0, 1) ** 38
    deep = 1 - .54 * smooth(.25, 1, slope)                                  # less light reaches down between the keys
    deep = np.where(slope > 0, deep + .22 * smooth(.2, .9, main) * slope, 1)
    lit = (.06 + 1.26 * main + .24 * fill + .10 * bounce) * deep
    lit *= 1 + .05 * (-x - y) * (top < 1)
    grain = np.random.default_rng(7).normal(0, .008, (size, size)).repeat(FINE, 0).repeat(FINE, 1)
    rgb = np.array(colour)[:, None, None] * (lit + grain) + .12 * shine
    alpha = np.clip((1 - edge) * n / 2 / FINE + .5, 0, 1)
    picture = np.concatenate([np.clip(rgb, 0, 1) ** (1 / 2.2) * alpha, alpha[None]])
    small = picture.reshape(4, size, FINE, size, FINE).mean((2, 4))
    small[:3] /= np.maximum(small[3], 1e-4)
    return Image.fromarray((np.clip(small, 0, 1).transpose(1, 2, 0) * 255 + .5).astype("uint8"), "RGBA")


GRAPHITE = (.057, .069, .086)

if __name__ == "__main__":
    keycap(GRAPHITE).save(sys.argv[1], quality=92, method=6)
