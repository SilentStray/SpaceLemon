"""White that is left between curls and strands of hair when a character is cut out.
A patch goes when it is as flat and white as the page was, hair is on all sides of it, and a drawn line runs around it. Shine on the hair has no line, clothes and eyes have no hair around them."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import ConvexHull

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


def _like(c, hair, skin):
    """Which of these colours are hair: one of its colours, or the same tint in shadow. Grey and black have no tint to go by."""
    near = np.abs(c[:, None] - hair[None]).max(-1).min(-1) <= 26
    tinted = hair[hair.max(1) - hair.min(1) > .35 * hair.max(1)]
    if len(tinted) * 2 < len(hair):
        return near
    top = np.maximum(c.max(1), 1)
    tint = np.abs(c[:, None] / top[:, None, None] - (tinted / tinted.max(1, keepdims=True))[None]).max(-1).min(-1) <= .16
    own = np.abs(c / top[:, None] - skin / max(1, skin.max())).max(1) <= .08  # skin can have the tint of the hair: a white shell on it stays
    return near | tint & (top <= hair.max() + 10) & (top > 60) & ~own


def _jagged(me):
    """Bones and letters: much smaller than the smooth outline around them. A gap is a drop or a crescent."""
    at = np.argwhere(me & ~ndi.binary_erosion(me))
    if len(at) < 12 or np.ptp(at, axis=0).min() < 4:
        return False
    return me.sum() < ConvexHull(at).volume * .62


def find(im, box=None):
    """-> the mask of the patches, or None. box: the square around the head, when it is known"""
    px = np.asarray(im.convert("RGBA"))
    rgb, alpha = px[..., :3].astype(np.int16), px[..., 3]
    h, w = alpha.shape
    if alpha.min() > 250:  # not cut out
        return None
    u = max(h, w) / 2400
    if ((rgb.min(-1) >= 210) & (alpha > 200)).sum() < 45 * u * u:
        return None
    body = (alpha > 200).sum()
    box = box or heads.where(im)[0]
    side = box[2] - box[0]
    hair = _hair(rgb, alpha, box)
    if hair is None or hair.mean() > 205:  # white hair: a gap and a curl look the same
        return None
    pale = hair.mean() > 150 and (hair.max(1) - hair.min(1)).mean() < 40  # silver: only what is as clear as before counts, or its shine goes too
    face = np.s_[max(0, int(box[1] + side * .5)):max(1, int(box[1] + side * .8)), max(0, int(box[0] + side * .35)):max(1, int(box[0] + side * .65))]
    seen = rgb[face][alpha[face] > 200]
    skin = np.median(seen, axis=0) if len(seen) else np.zeros(3)
    out = np.zeros((h, w), bool)

    def inside(x, y):  # eyes and teeth are here
        x, y = (x - box[0]) / side, (y - box[1]) / side
        return .24 < x < .76 and .35 < y < .76 or .36 < x < .64 and .35 < y < .95
    r = max(4, round(13 * u))
    rand = ndi.distance_transform_edt(np.pad(alpha > 128, 1))[1:-1, 1:-1]  # how far inside the figure
    low_, high, badges = rgb.min(-1), rgb.max(-1), []
    for cream in (False, True):  # first the white of the page, then patches that were drawn a little darker, with stricter rules
        if cream and pale:
            break
        lab, n = ndi.label((low_ >= 210) & (high >= 235) & (high - low_ < 40) & (alpha > 200) & ~out if cream else (low_ >= 246) & (alpha > 200))
        if not n:
            continue
        size = np.bincount(lab.ravel())
        fit = np.flatnonzero((size >= 45 * u * u) & (size <= body * .006))
        fit, places = fit[fit > 0], ndi.find_objects(lab)
        fit = fit[np.argsort(-size[fit])]  # the large ones first
        for k in fit:
            sy, sx = places[k - 1]
            cy, cx = (sy.start + sy.stop) / 2, (sx.start + sx.stop) / 2
            if not (box[0] - side * .6 < cx < box[2] + side * .6 and box[1] - side * .2 < cy < box[3] + side * 1.6):
                continue
            part = np.s_[max(0, sy.start - r):sy.stop + r, max(0, sx.start - r):sx.stop + r]
            me, c, a = lab[part] == k, rgb[part], alpha[part]
            edge = me & ~ndi.binary_erosion(me)
            deep = np.percentile(rand[part][edge], 25) / u  # shine and badges lie in the figure, a loop of hair follows its outline
            top, low = cy < box[1] + side * .42, cy > box[1] + side * 1.1
            holes = top and (ndi.binary_fill_holes(me).sum() > me.sum() * 1.04 or _jagged(me))
            if holes or top and deep > 22 and size[k] > 800 * u * u:
                badges.append((cx, cy))
            if top and (holes or deep > 22 or any(np.hypot(cx - x, cy - y) < side * .3 for x, y in badges)):  # a skull comes in pieces  # inside a hat: a badge, a skull
                continue
            far = ndi.distance_transform_edt(~me)
            ring = (far > 5 * u) & (far <= r)
            flat = c[ndi.binary_erosion(me, iterations=2)] if me.sum() > 150 else c[me]
            if cream:  # only around the head and at the outline, or the shine on boots and cloth goes too
                if not (box[0] - side * .25 < cx < box[2] + side * .25 and cy < box[3] + side * .25) or inside(cx, cy) or deep > 14:
                    continue
                if not len(flat) or np.ptp(np.percentile(flat, (10, 90), axis=0), axis=0).max() > 24:
                    continue
            if not cream and len(flat) and ((flat.min(-1) >= (250 if pale or deep > 14 else 246)).mean() < .9 or np.median(flat.min(-1)) < 247):
                continue
            lum = c.mean(-1)
            seen = ring & (a > 128)
            if seen.sum() < ring.sum() * (.5 if pale else .3):
                continue
            near = np.abs(c[seen][:, None] - hair[None]).max(-1).min(-1) <= 26 if pale else _like(c[seen], hair, skin)
            dark = lum[seen] < 70
            level = np.median(hair.mean(-1))
            # hair on every side: looked at in eight directions
            ys, xs = np.nonzero(seen)
            my, mx = np.argwhere(me).mean(0)
            way = ((np.arctan2(ys - my, xs - mx) + np.pi) / (2 * np.pi) * 8).astype(int) % 8
            good, least = near | dark, .45
            if not (pale or inside(cx, cy) or low or top or deep > 30):  # a curl may lie against the neck or a shoulder
                most = np.maximum(c[seen].max(1), 1)
                good, least = good | (np.abs(c[seen] / most[:, None] - skin / max(1, skin.max())).max(1) <= .12) & (most > 60), .3
            sides = [good[way == d].mean() for d in range(8) if (way == d).sum() > len(way) * .04]
            if near.mean() < (.7 if low else .45) or good.mean() < (.88 if cream else .8) or min(sides, default=0) < least:
                continue
            if box[0] < cx < box[2] and box[1] + side * .35 < cy < box[3]:  # lips can have the colour of the hair: then there is skin around them
                m = round(45 * u)
                wide = np.s_[max(0, sy.start - m):sy.stop + m:3, max(0, sx.start - m):sx.stop + m:3]
                o = rgb[wide][alpha[wide] > 200]
                bare = (np.abs(o / np.maximum(o.max(1), 1)[:, None] - skin / max(1, skin.max())).max(1) <= .08) & (o.max(1) > 150)
                if bare.sum() > _like(o, hair, skin).sum():
                    continue
            # the line: the darkest point just outside the patch, all around it
            line = ndi.minimum_filter(np.where(me, 255, np.where(a > 128, lum, 0)), size=2 * max(2, round(5 * u)) + 1)[edge]
            if (line < (110 if level < 90 else min(level * .72, 120))).mean() < .85:
                continue
            out[part] |= me
            if not pale:  # the page is a little darker towards the line in some drawings: that part goes too
                wide = ndi.binary_propagation(me, mask=(c.min(-1) >= 222) & (c.max(-1) - c.min(-1) < 26) & (a > 128))
                if wide.sum() <= me.sum() * 4:
                    out[part] |= wide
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
