"""Gives an animation the timing of hand-drawn anime. The video model moves evenly, 16 pictures a second, and that looks like a computer made it.
An animator makes fewer drawings: one stays longer where little happens, and they follow each other quickly where something does."""
import os

import numpy as np
from PIL import Image

PACE = {"drawn": 8, "few": 6}  # drawings a second, on average
BEAT = 1 / 16  # the pictures of the model
LONGEST = 5


def _change(pics):
    """How much every picture differs from every other one nearby: the moving part counts, not its size. -> table [first][steps later]"""
    small = []
    for p in pics:
        p = p.convert("RGBA")
        page = Image.new("RGBA", p.size, (128, 128, 128, 255))
        page.alpha_composite(p)
        page.thumbnail((256, 256), Image.BILINEAR)
        small.append(np.asarray(page.convert("RGB")).astype(np.float32))
    far = lambda a, b: float(np.sort(np.abs(a - b).max(-1).ravel())[-max(1, a.shape[0] * a.shape[1] // 25):].mean())  # a blink counts too
    return [[far(a, b) for b in small[i + 1:i + 1 + LONGEST]] for i, a in enumerate(small)]


def choose(table, want):
    """Which pictures are kept. A new drawing comes when enough has changed since the last one; `enough` is set so that about `want` are used."""
    n = len(table)

    def walk(enough):
        keep, i = [0], 0
        while True:
            step = next((k for k, d in enumerate(table[i], 1) if k >= LONGEST or d >= (enough * 2.2 if k == 1 else enough)), None)
            if step is None:
                return keep
            i += step
            keep.append(i)
    lo, hi = 0.0, 256.0
    best = walk(hi)
    for _ in range(24):
        mid = (lo + hi) / 2
        got = walk(mid)
        if abs(len(got) - want) < abs(len(best) - want):
            best = got
        lo, hi = (mid, hi) if len(got) > want else (lo, mid)
    return [k for k in best if k < n]


def retime(path, pace):
    """Replaces the file by one with fewer drawings that take turns at an uneven pace. It takes as long as before. -> how many drawings"""
    pics, time = [], 0
    with Image.open(path) as im:
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            one = im.convert("RGBA")  # this also reads how long it stays
            time += im.info.get("duration") or 62
            pics.append(one)
            while len(pics) * BEAT * 1000 < time - 25:  # equal pictures are kept as one that stays longer
                pics.append(one)
    n = len(pics)
    if n < 6:
        return n
    keep = choose(_change(pics), max(3, round(n * BEAT * PACE[pace])))
    at = [round(k * BEAT * 1000) for k in [*keep, n]]
    out = [pics[k] for k in keep]
    out[0].save(path + ".part", "WEBP", save_all=True, append_images=out[1:], duration=[b - a for a, b in zip(at, at[1:])], loop=0, quality=92, alpha_quality=97, method=2)
    os.replace(path + ".part", path)
    return len(out)
