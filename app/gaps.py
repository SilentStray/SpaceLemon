"""White that is left between curls and strands of hair when a character is cut out.
A patch goes when it is as flat and white as the page was, hair is on all sides of it, and a drawn line runs around it. Shine on the hair has no line, clothes and eyes have no hair around them."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import heads


def _hair(rgb, alpha, box):
    """The colours of the hair: what there is most of along the top and the sides of the head. -> colours, or None"""
    h, w = alpha.shape
    x0, y0, x1, y1 = (int(v) for v in box)
    side = x1 - x0
    top = np.s_[max(0, y0):max(1, y0 + int(side * .42)), max(0, x0):min(w, x1)]
    c, a = rgb[top][::3, ::3].reshape(-1, 3), alpha[top][::3, ::3].ravel()
    c = c[(a > 250) & (c.min(1) < 225)]
    if len(c) < 200:
        return None
    codes, n = np.unique((c // 20).astype(int) @ (1, 100, 10000), return_counts=True)
    best = codes[np.argsort(-n)][:8][np.sort(n)[::-1][:8] > len(c) * .025]
    out = np.stack([best % 100, best // 100 % 100, best // 10000], 1) * 20 + 10.0
    face = np.s_[max(0, int(y0 + side * .55)):max(1, int(y0 + side * .72)), max(0, int(x0 + side * .38)):max(1, int(x0 + side * .62))]
    skin = np.median(rgb[face].reshape(-1, 3), axis=0) if rgb[face].size else np.zeros(3)
    out = out[np.abs(out - skin).max(1) > 30]  # shine on the skin is not a gap
    return out if len(out) else None


def find(im, box=None):
    """-> the mask of the patches, or None. box: the square around the head, when it is known"""
    px = np.asarray(im.convert("RGBA"))
    rgb, alpha = px[..., :3].astype(np.int16), px[..., 3]
    h, w = alpha.shape
    if alpha.min() > 250:  # not cut out
        return None
    white = (rgb.min(-1) >= 246) & (alpha > 200)
    lab, n = ndi.label(white)
    if not n:
        return None
    size = np.bincount(lab.ravel())
    u = max(h, w) / 2400
    body = (alpha > 200).sum()
    fit = np.flatnonzero((size >= 45 * u * u) & (size <= body * .006))
    fit = fit[fit > 0]
    if not len(fit):
        return None
    box = box or heads.where(im)[0]
    side = box[2] - box[0]
    hair = _hair(rgb, alpha, box)
    if hair is None or hair.mean() > 205:  # white hair: a gap and a curl look the same
        return None
    places, out = ndi.find_objects(lab), np.zeros((h, w), bool)
    r = max(4, round(13 * u))
    rand = ndi.distance_transform_edt(np.pad(alpha > 128, 1))[1:-1, 1:-1]  # how far inside the figure
    for k in fit:
        sy, sx = places[k - 1]
        cy, cx = (sy.start + sy.stop) / 2, (sx.start + sx.stop) / 2
        if not (box[0] - side * .6 < cx < box[2] + side * .6 and box[1] - side * .2 < cy < box[3] + side * 1.6):
            continue
        part = np.s_[max(0, sy.start - r):sy.stop + r, max(0, sx.start - r):sx.stop + r]
        me, c, a = lab[part] == k, rgb[part], alpha[part]
        if cy < box[1] + side * .42 and rand[part][me].min() > 22 * u:  # inside a hat: a badge, a skull
            continue
        far = ndi.distance_transform_edt(~me)
        ring = (far > 5 * u) & (far <= r)
        flat = c[ndi.binary_erosion(me, iterations=2)] if me.sum() > 150 else c[me]
        if len(flat) and (flat.min(-1) >= 250).mean() < .9:
            continue
        lum = c.mean(-1)
        seen = ring & (a > 128)
        if seen.sum() < ring.sum() * .5:
            continue
        near = np.abs(c[seen][:, None] - hair[None]).max(-1).min(-1) <= 26
        dark = lum[seen] < 70
        level = np.median(hair.mean(-1))
        # hair on every side: looked at in eight directions
        ys, xs = np.nonzero(seen)
        my, mx = np.argwhere(me).mean(0)
        way = ((np.arctan2(ys - my, xs - mx) + np.pi) / (2 * np.pi) * 8).astype(int) % 8
        good = near | dark
        sides = [good[way == d].mean() for d in range(8) if (way == d).any()]
        if near.mean() < .45 or good.mean() < .8 or min(sides) < .45:
            continue
        # the line: the darkest point just outside the patch, all around it
        edge = me & ~ndi.binary_erosion(me)
        low = ndi.minimum_filter(np.where(me, 255, np.where(a > 128, lum, 0)), size=2 * max(2, round(5 * u)) + 1)[edge]
        if (low < (110 if level < 90 else min(level * .72, 120))).mean() < .85:
            continue
        out[part] |= me
    return out if out.any() else None


def clean(im):
    """-> the picture without these patches, or None when there are none"""
    mask = find(im)
    if mask is None:
        return None
    px = np.array(im.convert("RGBA"))
    u = max(px.shape[:2]) / 2400
    rgb, alpha = px[..., :3].astype(np.float32), px[..., 3].astype(np.float32)
    away, at = ndi.distance_transform_edt(~mask, return_indices=True)
    rim = ~mask & (away <= max(2, 4 * u)) & (alpha > 0)
    # the soft rim is part page, part line: how much, measured against the darkest colour beside it
    lum = rgb.mean(-1)
    k = 2 * max(2, round(4 * u)) + 1
    low = ndi.minimum_filter(lum, size=k)
    share = np.clip((255 - lum) / np.maximum(255 - low, 40), 0, 1)
    alpha[mask] = 0
    alpha[rim] *= share[rim]
    rgb[rim] = np.clip((rgb[rim] - 255 * (1 - share[rim, None])) / np.maximum(share[rim, None], .1), 0, 255)
    return Image.fromarray(np.dstack([rgb, alpha]).round().clip(0, 255).astype(np.uint8), "RGBA")
