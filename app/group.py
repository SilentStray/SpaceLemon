"""Several saved pictures together in one: every figure stays exactly as it is, they stand side by side in one, two or three rows, and the scene is drawn around them (around.py)."""
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import gaps
import heads

LEAST, MOST = 2, 12
RISE, FAR = .34, .9  # how much of a figure shows above the row in front of it, and how much smaller each row further back is
CLOSE = .87  # neighbours may cover each other a little: arms, hair, a wide skirt
TALL = {"far": .6, "full": .92, "thigh": 1.4}  # the height of a figure on the page


def _figure(im):
    """One figure, cut to its edges, with what is needed to place it: how large the head is, and where the body is (without a staff or a cape)."""
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    (x0, y0, x1, y1), sure = heads.where(im)
    sure = sure > .3 and y0 < im.height * .7
    mass = (np.asarray(im.getchannel("A")) > 100).sum(0).cumsum()
    a, b = (int(np.searchsorted(mass, mass[-1] * q)) for q in (.04, .96))
    return {"im": im, "head": max(1.0, x1 - x0) if sure else None, "body": im.height - max(0, y0) if sure else im.height, "a": a, "b": max(b, a + 1), "face": (x0, y0, x1, y1) if sure else None}


class Group:
    """Stands in for one picture in around.py. """
    def __init__(self, ims):
        with ThreadPoolExecutor(4) as pool:
            self.all = list(pool.map(_figure, ims))
        tall = [f["body"] / f["head"] for f in self.all if f["head"]]
        usual = float(np.median(tall)) if tall else 1.0
        for f in self.all:  # heads of about the same size: somebody who sits is lower than somebody who stands. A wrong guess can't do much harm
            f["body_"] = min(1.08, max(.78, f["body"] / f["head"] / usual)) if f["head"] else 1.0
            z = f["zoom"] = f["body_"] / f["body"]
            f["tall"] = min(1.5, f["im"].height * z)  # with a hat, or a staff above the head
            f["left"], f["right"] = f["a"] * z, f["b"] * z
            f["wide"] = f["right"] - f["left"]

    def rows(self, n):
        """Front row first: that is where the ones who sit or kneel go. In a row they stand in the order they were chosen."""
        low = sorted(range(len(self.all)), key=lambda i: round(self.all[i]["body_"], 1)) if n > 1 else range(len(self.all))
        out, rest = [], list(low)
        for k in range(n, 0, -1):
            m = -(-len(rest) // k)
            out.append([self.all[i] for i in sorted(rest[:m])])
            rest = rest[m:]
        return out

    def plan(self, w, h, shot):
        """(rows, height in pixels of a figure of usual size in the front row)"""
        best = None
        for n in range(1, min(3, len(self.all)) + 1):
            rows = self.rows(n)
            high = max(f["tall"] * FAR ** i + RISE * i for i, r in enumerate(rows) for f in r)
            k = min([TALL.get(shot, TALL["full"]) * h / high] + [w * .95 / (sum(f["wide"] for f in r) * (CLOSE if len(r) > 1 else 1) * FAR ** i) for i, r in enumerate(rows)])
            worth = k * .82 ** (n - 1)  # whoever stands behind is partly hidden, so another row has to be worth it
            if best is None or worth > best[0]:
                best = worth, rows, k
        return best[1:]

    def lay(self, w, h, shot, numbered=False):
        """The page with everybody on it, see-through where the scene goes. numbered: also who is where, 20 for the one furthest back, 40 for the next"""
        rows, k = self.plan(w, h, shot)
        who, spot = Image.new("L", (w, h)), 0
        page, ground = Image.new("RGBA", (w, h)), h * (.975 if shot != "thigh" else 1)
        if shot == "thigh":  # the legs run off the page, when there is room for that
            top = max(f["tall"] * FAR ** i + RISE * i for i, r in enumerate(rows) for f in r) * k
            ground = max(ground, h * .05 + top)
        for i in range(len(rows) - 1, -1, -1):
            r, s = rows[i], k * FAR ** i
            wide = [f["wide"] * s for f in r]
            gap = min(h * .05, (w * .95 - sum(wide)) / max(1, len(r) - 1)) if len(r) > 1 else 0
            if i and len(r) > 1:  # spread out, so the faces are seen between the heads in front
                gap = min(max(gap, h * .12), (w * .9 - sum(wide)) / (len(r) - 1))
            x, spots = (w - sum(wide) - gap * (len(r) - 1)) / 2, []
            for f, v in zip(r, wide):
                spots.append((x - f["left"] * s, f))
                x += v + gap
            for x, f in sorted(spots, key=lambda q: -q[1]["body_"]):  # the lower ones are in front, so no face is hidden
                z = f["zoom"] * s
                im = f["im"].resize((max(1, round(f["im"].width * z)), max(1, round(f["im"].height * z))), Image.LANCZOS)
                x = min(max(w * .01, x), w * .99 - im.width) if im.width < w * .98 else (w - im.width) / 2
                layer = Image.new("RGBA", (w, h))
                layer.paste(im, (round(x), round(ground - RISE * i * k - im.height)))
                page.alpha_composite(layer)
                spot += 1
                who.paste(20 * spot, (0, 0), layer.getchannel("A").point(lambda v: 255 if v > 127 else 0))
                f["layer"] = layer
                f["spot"], f["box"] = spot, (round(x), round(ground - RISE * i * k - im.height), im.width, im.height)
        return (page, who) if numbered else page

    def order(self):
        """From the one furthest back to the one in front, after lay."""
        return sorted(range(len(self.all)), key=lambda i: self.all[i]["spot"])


def clean(im):
    """A picture ready for a group: without leftovers of white between the curls."""
    im = im.convert("RGBA")
    return gaps.clean(im) or im


def who(j, folder):
    return [os.path.join(folder, j["id"], f"who_{i}.png") for i in range(len(j["group"]))]


def load(j, folder):
    ims = []
    for p in who(j, folder):
        with Image.open(p) as im:
            ims.append(im.convert("RGBA"))
    return Group(ims)
