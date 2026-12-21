"""Poses: a stick figure of 18 points that the new sticker follows. Read from a picture, or drawn by hand in the window.

A pose is {"w", "h": the shape of the page, "points": 18 x [x, y] from 0 to 1 or None when that part is not seen, "strength"}."""
import os
import re

import cv2
import numpy as np
from PIL import Image

import store

MODEL = "noobaiXLControlnet_openposeModel.safetensors"
READER = os.path.join(store.ENGINE, "models", "pose", "dw-ll_ucoco_384.onnx")
DIR = os.path.join(store.DATA, "poses")
# 0 nose, 1 neck, 2-4 right arm, 5-7 left arm, 8-10 right leg, 11-13 left leg, 14-17 right eye, left eye, right ear, left ear
LIMBS = ((1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16), (0, 15), (15, 17))
COLOURS = ((255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85), (0, 255, 170),
           (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85))
COCO = (0, None, 6, 8, 10, 5, 7, 9, 12, 14, 16, 11, 13, 15, 2, 1, 4, 3)  # where the reader puts each point
_session = None


def check(p):
    """A pose from the window, made safe. None = no pose."""
    if not p:
        return None
    try:
        pts = [None if not q else [min(1.5, max(-.5, float(q[0]))), min(1.5, max(-.5, float(q[1])))] for q in p["points"]]
        w, h, s = float(p["w"]), float(p["h"]), float(p.get("strength") or .8)
    except (KeyError, TypeError, ValueError, IndexError):
        raise store.Problem("The pose could not be read. Choose it again.") from None
    if len(pts) != 18 or not (w > 0 and h > 0 and .2 < w / h < 5):
        raise store.Problem("The pose could not be read. Choose it again.")
    if sum(q is not None for q in pts) < 5:
        raise store.Problem("The pose needs at least 5 points.")
    return {"w": round(w), "h": round(h), "points": pts, "strength": min(1.2, max(.1, s))}


def _look(rgb, box):
    """The reader's answer for one part of the picture: 133 points in pixels (17 of the body first, 68 of the face from 23 on), and how sure it is of each."""
    global _session
    if _session is None:
        import onnxruntime as ort
        if not os.path.isfile(READER):
            raise store.Problem("The pose reader is missing: " + READER)
        o = ort.SessionOptions()
        o.intra_op_num_threads = 4  # leaves the computer free while headshots are made
        _session = ort.InferenceSession(READER, o, providers=["CPUExecutionProvider"])
    W, H, (x0, y0, x1, y1) = 288, 384, box
    k = max((x1 - x0) / W, (y1 - y0) / H) * 1.25
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    m = np.array([[1 / k, 0, W / 2 - cx / k], [0, 1 / k, H / 2 - cy / k]])
    im = cv2.warpAffine(rgb, m, (W, H), flags=cv2.INTER_AREA if k > 1 else cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    a = (im[..., ::-1].astype(np.float32) - (103.53, 116.28, 123.675)) / (57.375, 57.12, 58.395)
    sx, sy = _session.run(None, {"input": a.transpose(2, 0, 1)[None].astype(np.float32)})
    x, y, sure = sx[0].argmax(1) / 2, sy[0].argmax(1) / 2, np.minimum(sx[0].max(1), sy[0].max(1))
    return np.stack([(x - W / 2) * k + cx, (y - H / 2) * k + cy], 1), sure


def _find(rgb):
    """The points of the figure in a picture and how sure the reader is, or None."""
    h, w = rgb.shape[:2]
    seen = np.abs(rgb.astype(int) - np.median(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]), axis=0)).max(2) > 24
    ys, xs = np.nonzero(seen)
    box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) if len(xs) > 50 else (0, 0, w, h)
    for _ in range(3):  # look again at only the part where somebody was found
        pts, sure = _look(rgb, box)
        ok = np.arange(len(sure)) < 17
        ok &= sure > .3
        if ok.sum() < 5:
            return None
        (a, b), (c, d) = pts[ok].min(0), pts[ok].max(0)
        g = .12 * max(c - a, d - b)
        box = (max(0, a - g), max(0, b - g), min(w, c + g), min(h, d + g))
    return pts, sure


def read(im):
    """The pose of the (largest) person in a picture."""
    im = im.convert("RGBA")
    page = Image.new("RGBA", im.size, "white")
    page.alpha_composite(im)
    page = page.convert("RGB")
    page.thumbnail((1600, 1600))
    rgb = np.asarray(page)
    h, w = rgb.shape[:2]
    best = None
    for turn in (0, 1, 3):  # the reader expects people upright, so somebody lying down is also looked at on either side
        got = _find(np.ascontiguousarray(np.rot90(rgb, turn)))
        got = got and (got[0][:17], got[1][:17])
        if got and (best is None or got[1].sum() > best[1].sum() * 1.08):
            (x, y), sure = got[0].T, got[1]
            best = np.stack({0: (x, y), 1: (w - 1 - y, x), 3: (y, h - 1 - x)}[turn], 1), sure
    if best is None:
        raise store.Problem("No person was found in this picture. Try one with one clear figure, or draw the pose yourself.")
    pts, ok = best[0], best[1] > .3
    out = [None if i is None or not ok[i] else [float(pts[i][0] / w), float(pts[i][1] / h)] for i in COCO]
    if out[2] and out[5]:
        out[1] = [(out[2][0] + out[5][0]) / 2, (out[2][1] + out[5][1]) / 2]
    p, k, ox, oy = fit({"w": w, "h": h, "points": out, "strength": .8})
    return {"pose": p, "place": [round(v, 4) for v in (ox / p["w"], oy / p["h"], w * k / p["w"], h * k / p["h"])]}  # where the picture lies under the figure


def inside(im):
    """The points of the figure, from 0 to 1 of this very picture. None if nobody can be read."""
    try:
        got = read(im)
    except store.Problem:
        return None
    x, y, w, h = got["place"]
    return [None if not q else [round((q[0] - x) / w, 4), round((q[1] - y) / h, 4)] for q in got["pose"]["points"]]


def fit(p):
    """The figure in the middle of the page shape that suits it, with room around it for hair, hands and feet. Also how it was scaled and moved."""
    q = np.array([[x[0] * p["w"], x[1] * p["h"]] for x in p["points"] if x])
    (a, b), (c, d) = q.min(0), q.max(0)
    w, h = max(c - a, 1), max(d - b, 1)
    head = h * .14 if p["points"][0] else h * .05  # the top of the head is above the highest point
    foot = h * .06  # and shoes are below the lowest
    W, H = size((w * 1.35, (h + head + foot) * 1.14))
    k = min(W / (w * 1.35), H / ((h + head + foot) * 1.14))
    ox, oy = W / 2 - (a + c) / 2 * k, H / 2 - (b - head + d + foot) / 2 * k
    return {**p, "w": W, "h": H, "points": [None if not x else [round((x[0] * p["w"] * k + ox) / W, 4), round((x[1] * p["h"] * k + oy) / H, 4)] for x in p["points"]]}, k, ox, oy


def size(shape):
    """The drawing size that is closest to this shape."""
    from engine import SIZES
    return min(SIZES.values(), key=lambda s: abs(np.log(s[0] / s[1] * shape[1] / shape[0])))


def onto(p, W, H):
    """The same figure, as large as it was drawn or as large as fits, in the middle of a page of another shape."""
    k = min(W / p["w"], H / p["h"])
    ox, oy = (W - p["w"] * k) / 2, (H - p["h"] * k) / 2
    return {**p, "w": W, "h": H, "points": [None if not x else [(x[0] * p["w"] * k + ox) / W, (x[1] * p["h"] * k + oy) / H] for x in p["points"]]}


def draw(p, W, H):
    """The stick figure as the engine wants to see it."""
    im, t = np.zeros((H, W, 3), np.uint8), max(4, round(max(W, H) / 1024 * 8))
    q = [None if not x else (x[0] * W, x[1] * H) for x in p["points"]]
    for (a, b), c in zip(LIMBS, COLOURS):
        if q[a] and q[b]:
            (x0, y0), (x1, y1) = q[a], q[b]
            poly = cv2.ellipse2Poly((round((x0 + x1) / 2), round((y0 + y1) / 2)), (max(1, round(np.hypot(x1 - x0, y1 - y0) / 2)), t), round(np.degrees(np.arctan2(y1 - y0, x1 - x0))), 0, 360, 1)
            cv2.fillConvexPoly(im, poly, [round(v * .6) for v in c], cv2.LINE_AA)
    for x, c in zip(q, COLOURS):
        if x:
            cv2.circle(im, (round(x[0]), round(x[1])), t, c, -1, cv2.LINE_AA)
    return Image.fromarray(im)


def put(g, j, folder):
    """Makes the first drawing of this sticker follow its pose."""
    p = j.get("pose")
    if not p or "13" not in g:
        return
    if not os.path.isfile(os.path.join(store.ENGINE, "models", "controlnet", MODEL)):
        raise store.Problem("The model for poses is not here. Open Advanced, press Set up models, and tick Poses. Or take the pose off.")
    from engine import PAGE
    W, H = PAGE.get(j.get("shape")) or size((p["w"], p["h"]))
    if j.get("shape") in PAGE:
        p = onto(p, W, H)
    name = j["id"] + "_pose.png"
    os.makedirs(folder, exist_ok=True)
    draw(p, W, H).save(os.path.join(folder, name))
    g["100"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": MODEL}}
    g["101"] = {"class_type": "LoadImage", "inputs": {"image": name}}
    g["102"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["10", 0], "negative": ["11", 0], "control_net": ["100", 0], "image": ["101", 0],
                                                                    "strength": p["strength"], "start_percent": 0.0, "end_percent": .85, "vae": ["3", 2]}}
    g["13"]["inputs"].update(positive=["102", 0], negative=["102", 1])
    # the page has the shape of the pose, and is not changed for another try
    g["12"] = {"class_type": "EmptyLatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}}
    g["13"]["inputs"]["extra_tries"] = 0


# ---------------------------------------------------------------- saved poses
def _file(name):
    name = " ".join(re.sub(r"[^\w +()-]+", " ", str(name or "")).split())[:40]
    if not name:
        raise store.Problem("Give the pose a name.")
    return name, os.path.join(DIR, name + ".json")


def saved():
    out = []
    for f in sorted(os.listdir(DIR), key=str.lower) if os.path.isdir(DIR) else []:
        if f.endswith(".json"):
            p = store.read_json(os.path.join(DIR, f), None)
            if p:
                out.append({"name": f[:-5], "pose": p})
    return out


def keep(name, p):
    name, f = _file(name)
    if os.path.exists(f):
        raise store.Problem(f"There is already a pose called {name}.")
    p = check(p)
    if not p:
        raise store.Problem("There is no pose to save.")
    store.write_json(f, p)


def drop(name):
    f = _file(name)[1]
    if not os.path.isfile(f):
        raise store.Problem("That pose was not found.")
    d = os.path.join(store.DATA, "removed", "_poses")
    os.makedirs(d, exist_ok=True)
    os.replace(f, os.path.join(d, os.path.basename(f)))
