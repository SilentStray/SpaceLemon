"""Gives an animation the timing of hand-drawn anime. The video model moves evenly, 16 pictures a second, and that looks like a computer made it.
An animator makes fewer drawings: one stays longer where little happens, and they follow each other quickly where something does."""
import os

import numpy as np
from PIL import Image

PACE = {"drawn": 8, "few": 6}  # drawings a second, on average
BEAT = 1 / 16  # the pictures of the model
LONGEST = 5


def _change(small):
    """How much every picture differs from every other one nearby: the moving part counts, not its size. -> table [first][steps later]"""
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


def pick(pics, pace):
    """Which pictures of a movement are kept. pics: on one flat colour, as arrays (height, width, 3) from 0 to 255."""
    n = len(pics)
    if not pace or n < 6:
        return list(range(n))
    small = []
    for p in pics:
        im = Image.fromarray(p)
        im.thumbnail((256, 256), Image.BILINEAR)
        small.append(np.asarray(im).astype(np.float32))
    return choose(_change(small), max(3, round(n * BEAT * PACE[pace])))


def finish(folder, parts, to, rate=16, quality=98):
    """Joins the drawings of every part to one animation, cut to what is seen. It is compressed only once, here. -> how many drawings
    parts: folders with pictures without any loss, named by their place in time, and length.txt: how many places there are."""
    files, at, box = [], [], None
    start = 0
    for p in parts:
        d = os.path.join(folder, p)
        for f in sorted(x for x in os.listdir(d) if x.endswith(".png")):
            files.append(os.path.join(d, f))
            at.append(start + int(f[:-4]))
        with open(os.path.join(d, "length.txt")) as f:
            start += int(f.read())
    for f in files:
        with Image.open(f) as im:
            size, b = im.size, im.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
        box = b if not box else box if not b else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if not box:
        raise ValueError("No character was found in the animation. Try again.")
    box = (max(0, box[0] - 8), max(0, box[1] - 8), min(size[0], box[2] + 8), min(size[1], box[3] + 8))
    at = [round(k * 1000 / rate) for k in [*at, start]]
    out = []
    for f in files:
        with Image.open(f) as im:
            out.append(im.convert("RGBA").crop(box))
    out[0].save(to + ".part", "WEBP", save_all=True, append_images=out[1:], duration=[b - a for a, b in zip(at, at[1:])], loop=0, quality=quality, alpha_quality=100, method=2)
    os.replace(to + ".part", to)
    return len(out)
