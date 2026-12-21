"""Headshots: a small square picture of the head, for every list of characters. Kept in data/heads."""
import hashlib
import os
import threading

import numpy as np
from PIL import Image

import pose
import store

DIR = os.path.join(store.DATA, "heads")
SIZE = 192
one = threading.Lock()  # one at a time, so the computer stays quick


def _file(rel, path):
    return os.path.join(DIR, hashlib.md5((store.current()["id"] + rel.lower()).encode()).hexdigest()[:20] + f"_{int(os.path.getmtime(path))}.png")


def find(rgb):
    """(middle x, middle y, side) of the head in pixels, and how sure. The face outline gives the size and the tilt."""
    h, w = rgb.shape[:2]
    best = None
    for turn in (0, 1, 3):  # somebody lying down is also looked at on either side
        got = pose._find(np.ascontiguousarray(np.rot90(rgb, turn)))
        if got:
            (x, y), sure = got[0].T, float(got[1][23:91].mean())
            if best is None or sure > best[1] * 1.15:
                best = np.stack({0: (x, y), 1: (w - 1 - y, x), 3: (y, h - 1 - x)}[turn], 1), sure
        if best and best[1] > .55:
            break
    if best is None or best[1] < .2:
        return None, best[1] if best else 0.0
    face = best[0][23:91]
    chin, bridge = face[8], face[27]
    up = bridge - chin
    size = max(float(np.hypot(*up)), .8 * float(np.hypot(*(face[16] - face[0]))), 1)
    x, y = bridge + up / max(float(np.hypot(*up)), 1) * size * .2
    return (float(x), float(y), size * 3.1), best[1]


def where(im):
    """The square around the head, in pixels of the picture, and how sure."""
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    small = im.copy()
    small.thumbnail((1400, 1400))
    page = Image.new("RGBA", small.size, "white")
    page.alpha_composite(small)
    got, sure = find(np.asarray(page.convert("RGB")))
    if not got:  # a small figure, such as one beside a tall staff: look again from closer by
        h = im.height // 2
        near = Image.new("RGBA", im.size, "white")
        near.alpha_composite(im)
        near = np.asarray(near.convert("RGB"))
        tries = [(find(near[y:y + h]), y) for y in (0, im.height // 5, im.height // 2)] if h > 200 else []
        (got, sure), top = max(tries, key=lambda x: x[0][1] if x[0][0] else -1, default=((None, sure), 0))
        if got:
            k = small.width / im.width
            got = got[0] * k, (got[1] + top) * k, got[2] * k
    if got:
        x, y, side = got
        alpha = np.asarray(small.getchannel("A")) > 100
        for _ in range(3):  # seen from the side, the head is behind the face: go to the middle of face and hair
            x0, y0 = max(0, int(x - side * .5)), max(0, int(y - side * .5))
            mass = alpha[y0:max(y0 + 1, int(y + side * .2)), x0:max(x0 + 1, int(x + side * .5))].sum(0)
            if mass.sum():
                x = min(got[0] + side * .22, max(got[0] - side * .22, x0 + float((mass * np.arange(len(mass))).sum() / mass.sum())))
        x, y, side = (v * im.width / small.width for v in (x, y, side))
    else:  # no face found: the top of the figure
        side = min(im.width, im.height * .3)
        a = np.asarray(im.getchannel("A"))[:max(1, int(side * .6))].sum(0)
        x, y = float((a * np.arange(im.width)).sum() / max(1, a.sum())), side / 2
    dx, dy = box[:2] if box else (0, 0)
    return (x - side / 2 + dx, y - side / 2 + dy, x + side / 2 + dx, y + side / 2 + dy), sure


def crop(im, SIZE=SIZE):
    im = im.convert("RGBA")
    (x0, y0, x1, y1), sure = where(im)
    side = x1 - x0
    out = im.transform((SIZE * 2, SIZE * 2), Image.AFFINE, (side / SIZE / 2, 0, x0, 0, side / SIZE / 2, y0), Image.BICUBIC) if side < SIZE * 4 else \
        im.crop((round(x0), round(y0), round(x1), round(y1)))
    return out.resize((SIZE, SIZE), Image.LANCZOS), sure


def head(rel):
    """The headshot file of a picture in the library. Made the first time it is needed."""
    path = store.sticker_path(rel)
    f = _file(rel, path)
    if not os.path.isfile(f):
        with one:
            if not os.path.isfile(f):
                with Image.open(path) as im:
                    out = crop(im)[0]
                os.makedirs(DIR, exist_ok=True)
                tmp = f + ".part"
                out.save(tmp, "PNG", compress_level=6)
                os.replace(tmp, f)
    return f
