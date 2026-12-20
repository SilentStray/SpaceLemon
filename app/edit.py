"""Editing part of a sticker: the brushed area is redrawn as a close-up and blended back. Everything outside it stays as it is."""
import base64
import io
import math
import os

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ndi

import store

COMMON = "adult woman, masterpiece, best quality, amazing quality, thick outlines, simple background, white background"
NEGATIVE = "lowres, worst quality, bad quality, bad anatomy, bad hands, extra digits, fewer digits, text, watermark, signature, multiple views"


def picture(data, mode="RGBA"):
    """A picture sent by the page (data URL, PNG)."""
    try:
        im = Image.open(io.BytesIO(base64.b64decode(str(data).split(",", 1)[1], validate=True)), formats=["PNG"])
        if im.width * im.height > 40_000_000:
            raise ValueError
        return im.convert(mode)
    except (ValueError, IndexError, OSError):
        raise store.Problem("The picture could not be read.") from None


def flat(im):
    page = Image.new("RGBA", im.size, "white")
    page.alpha_composite(im)
    return page.convert("RGB")


def prepare(folder, name, im, marked):
    """Saves what the engine needs and returns the place and size of the close-up."""
    m = marked.getchannel("A").point(lambda v: 255 if v > 60 else 0)
    if m.size != im.size or not m.getbbox():
        raise store.Problem("Brush over the part you want to redraw first.")
    x0, y0, x1, y1 = m.getbbox()
    side = max(x1 - x0, y1 - y0)
    pad = round(max(64, side * .45))
    least = min(448, im.width, im.height)  # enough surroundings to understand what is being drawn
    def span(a, b, limit):
        a, b = a - pad, b + pad
        if b - a < least:
            a, b = (a + b - least) // 2, (a + b + least) // 2
        if a < 0:
            a, b = 0, b - a
        if b > limit:
            a, b = a - (b - limit), limit
        return max(0, a), b
    x0, x1 = span(x0, x1, im.width)
    y0, y1 = span(y0, y1, im.height)
    w, h = x1 - x0, y1 - y0
    k = math.sqrt(1024 * 1024 / (w * h))
    W, H = (max(512, min(1536, round(v * k / 8) * 8)) for v in (w, h))
    soft = max(3, min(16, round(side * .015)))
    blend = m.filter(ImageFilter.MaxFilter(2 * soft + 1)).filter(ImageFilter.GaussianBlur(soft / 2))
    box = (x0, y0, x1, y1)
    page = flat(im)
    for d in (os.path.join(folder, "input"), os.path.join(folder, "drafts", name)):
        os.makedirs(d, exist_ok=True)
    put = lambda what: os.path.join(folder, "input", f"{name}_{what}.png")
    page.save(put("page"))
    page.crop(box).resize((W, H), Image.LANCZOS).save(put("crop"))
    blend.crop(box).save(put("blend"))
    # the engine may change a little more than is used, less and less towards the edge, so that the new lines meet the old ones
    wide = min(3 * soft, 60)
    area = m.filter(ImageFilter.BoxBlur(wide)).point(lambda v: min(255, v * 2)).filter(ImageFilter.GaussianBlur(soft))
    area.crop(box).resize((W, H), Image.BILINEAR).save(put("area"))
    im.save(os.path.join(folder, "drafts", name, "before.png"))
    blend.save(os.path.join(folder, "drafts", name, "blend.png"))
    return {"x": x0, "y": y0, "w": w, "h": h}


def graph(base, j):
    n, b, load = j["id"], j["box"], lambda what: {"class_type": "LoadImage", "inputs": {"image": f"{n}_{what}.png"}}
    mask = lambda what: {"class_type": "LoadImageMask", "inputs": {"image": f"{n}_{what}.png", "channel": "red"}}
    g = {k: base[k] for k in ("3", "4", "10", "11")}
    g["10"]["inputs"]["text"], g["11"]["inputs"]["text"] = j["full"], j["full_negative"]
    g.update({
        "80": load("crop"), "81": mask("area"), "87": load("page"), "88": mask("blend"),
        "82": {"class_type": "VAEEncode", "inputs": {"pixels": ["80", 0], "vae": ["3", 2]}},
        "83": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["82", 0], "mask": ["81", 0]}},
        "85": {"class_type": "DifferentialDiffusion", "inputs": {"model": ["3", 0], "strength": 1.0}},
        "13": {"class_type": "KSampler", "inputs": {"model": ["85", 0], "positive": ["10", 0], "negative": ["11", 0], "latent_image": ["83", 0],
                                                    "seed": j["seed"], "steps": 28, "cfg": 5.5, "sampler_name": "euler_ancestral", "scheduler": "beta", "denoise": j["amount"]}},
        "84": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}},
        "86": {"class_type": "ImageScale", "inputs": {"image": ["84", 0], "upscale_method": "lanczos", "width": b["w"], "height": b["h"], "crop": "disabled"}},
        "89": {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["87", 0], "source": ["86", 0], "x": b["x"], "y": b["y"], "resize_source": False, "mask": ["88", 0]}},
        "90": {"class_type": "SaveImage", "inputs": {"images": ["89", 0], "filename_prefix": n + "/page"}}})
    if j["outline"]:
        g["15"] = base["15"]
        g["15"]["inputs"]["image"] = ["89", 0]
        g["91"] = {"class_type": "MaskToImage", "inputs": {"mask": ["15", 1]}}
        g["92"] = {"class_type": "SaveImage", "inputs": {"images": ["91", 0], "filename_prefix": n + "/alpha"}}
        g["90"]["inputs"]["images"] = ["15", 0]
    return g


ROOM = 1 / 8  # how much larger the page gets for a figure that is cut off a little


def extend(im, sides, folder, name):
    """Puts a drawing on a page of the same shape with room on the sides where the figure is cut off, and marks what has to be drawn there."""
    im = im.convert("RGB")
    w, h = im.size
    W, H = (round(v * (1 + ROOM) / 8) * 8 for v in (w, h))
    px = np.asarray(im)
    rim = np.concatenate([px[:3].reshape(-1, 3), px[-3:].reshape(-1, 3), px[:, :3].reshape(-1, 3), px[:, -3:].reshape(-1, 3)])
    back = np.median(rim, axis=0)
    at = lambda a, b, room: 0 if b in sides and a not in sides else room if a in sides and b not in sides else room // 2
    x, y = at("left", "right", W - w), at("top", "bottom", H - h)
    # the old edge is continued outwards, so the model knows the colours it starts from; the rest is background
    page = np.empty((H, W, 3), np.uint8)
    page[:] = back.round().astype(np.uint8)
    mask = np.zeros((H, W), np.uint8)
    over = max(24, round(min(w, h) * .05))  # it starts a little inside the old picture, so the lines meet
    for side in sides:
        tall = side in ("top", "bottom")
        line = {"top": px[:3], "bottom": px[-3:], "left": px[:, :3].swapaxes(0, 1), "right": px[:, -3:].swapaxes(0, 1)}[side]
        hit = np.flatnonzero((np.abs(line.astype(int) - back).max(-1) > 36).all(0))
        wide = round(min(w, h) * .12)
        off, size = (x, w) if tall else (y, h)
        a, b = max(0, off + hit[0] - wide), min(W if tall else H, off + hit[-1] + wide)
        strip = line[0] if side in ("top", "left") else line[-1]
        if side == "top":
            page[:y, x:x + w], mask[:y + over, a:b] = strip, 255
        elif side == "bottom":
            page[y + h:, x:x + w], mask[y + h - over:, a:b] = strip, 255
        elif side == "left":
            page[y:y + h, :x], mask[a:b, :x + over] = strip[:, None], 255
        else:
            page[y:y + h, x + w:], mask[a:b, x + w - over:] = strip[:, None], 255
    page[y:y + h, x:x + w] = px
    # outside the marked part nothing of the continued edge may stay
    outside = np.ones((H, W), bool)
    outside[y:y + h, x:x + w] = False
    page[outside & (mask == 0)] = back.round().astype(np.uint8)
    m = Image.fromarray(mask)
    os.makedirs(folder, exist_ok=True)
    Image.fromarray(page).save(os.path.join(folder, name + "_wide.png"))
    m.filter(ImageFilter.GaussianBlur(over / 4)).save(os.path.join(folder, name + "_strip.png"))
    return {"w": W, "h": H}


def even(im, folder, name):
    """Makes the background of the added strip as plain as the rest, and throws the two helper pictures away."""
    px = np.array(im.convert("RGB"))
    strip = os.path.join(folder, name + "_strip.png")
    if os.path.isfile(strip):
        with Image.open(strip) as m:
            new = np.asarray(m.convert("L")) > 0
        if new.shape == px.shape[:2]:
            back = np.median(np.concatenate([px[:3].reshape(-1, 3), px[-3:].reshape(-1, 3), px[:, :3].reshape(-1, 3), px[:, -3:].reshape(-1, 3)]), axis=0)
            px[new & (np.abs(px.astype(int) - back).max(-1) < 14)] = back.round().astype(np.uint8)
    for x in (strip, os.path.join(folder, name + "_wide.png")):
        if os.path.isfile(x):
            os.remove(x)
    return Image.fromarray(px)


def extended(g, j):
    """Draws only the strip that extend() marked."""
    n = j["id"]
    g["10"]["inputs"]["text"] += ", simple background, white background"
    g["11"]["inputs"]["text"] = "(shadow, drop shadow, floor, ground, horizon:1.3), extra shoes, extra legs, multiple views, " + g["11"]["inputs"]["text"]
    g.update({
        "80": {"class_type": "LoadImage", "inputs": {"image": n + "_wide.png"}}, "81": {"class_type": "LoadImageMask", "inputs": {"image": n + "_strip.png", "channel": "red"}},
        "82": {"class_type": "VAEEncode", "inputs": {"pixels": ["80", 0], "vae": ["3", 2]}},
        "83": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["82", 0], "mask": ["81", 0]}},
        "85": {"class_type": "DifferentialDiffusion", "inputs": {"model": ["3", 0], "strength": 1.0}},
        "13": {"class_type": "KSampler", "inputs": {"model": ["85", 0], "positive": ["10", 0], "negative": ["11", 0], "latent_image": ["83", 0],
                                                    "seed": j["seed"], "steps": 28, "cfg": 5.5, "sampler_name": "euler_ancestral", "scheduler": "beta", "denoise": .95}},
        "84": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}},
        "89": {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["80", 0], "source": ["84", 0], "x": 0, "y": 0, "resize_source": False, "mask": ["81", 0]}},
        "70": {"class_type": "SaveImage", "inputs": {"images": ["89", 0], "filename_prefix": n + "/draft"}}})
    return g


def compose(folder, outputs):
    """Puts the new part into the original. Returns the file name."""
    names = {k: (outputs.get(k, {}).get("images") or [{}])[0].get("filename") for k in ("90", "92")}
    if not names["90"]:
        return None
    read = lambda f, mode: np.asarray(Image.open(os.path.join(folder, f)).convert(mode)).astype(np.float32)
    old, new, m = read("before.png", "RGBA"), read(names["90"], "RGB"), read("blend.png", "L")[..., None] / 255
    out = old.copy()
    out[..., :3] = np.where(m > 0, new, old[..., :3])  # the page was already blended, so this only protects what is outside
    if names["92"]:
        out[..., 3:] = old[..., 3:] * (1 - m) + read(names["92"], "L")[..., None] * m
    Image.fromarray(out.round().clip(0, 255).astype(np.uint8), "RGBA").save(os.path.join(folder, "edit.png"), compress_level=3)
    return "edit.png"


SURE = .9


def unback(im, marked, reach=30, solid=False):
    """Takes the background away inside the marked area: the flat, light colour that is left between hair, arms and legs.
    reach: how far a colour may be from the background, 5 to 120. solid: a draft, which keeps a white page instead of going transparent."""
    m = np.asarray(marked.getchannel("A")) > 60
    if marked.size != im.size or not m.any():
        raise store.Problem("Brush over the part where the background should go first.")
    edge = 8  # surroundings, to know the colour of the lines beside it
    ys, xs = np.where(m.any(1))[0], np.where(m.any(0))[0]
    part = np.s_[max(0, ys[0] - edge):ys[-1] + edge + 1, max(0, xs[0] - edge):xs[-1] + edge + 1]
    whole = np.array(im)
    px, m = whole[part].astype(np.float32), m[part]
    rgb, alpha = px[..., :3], px[..., 3]
    seen = m & (alpha > 128)
    if not seen.any():
        raise store.Problem("There is nothing left to remove in the marked part.")
    # the background is the commonest colour, and light ones count for much more
    q = (rgb[seen] // 8).astype(np.int64)
    codes, back, n = np.unique(q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2], return_inverse=True, return_counts=True)
    dark = 255 - np.array([codes // 1024, codes // 32 % 32, codes % 32]).min(0) * 8.0
    colour = np.median(rgb[seen][back.ravel() == np.argmax(n * (.02 + np.exp(-dark / 30)))], axis=0)
    far = np.abs(rgb - colour).max(-1)
    gone = seen & (far <= reach)
    lab, count = ndi.label(gone)
    size = np.bincount(lab.ravel(), minlength=count + 1)
    size[0] = 0
    size[size < max(12, (im.height / 1000) ** 2 * 30)] = 0  # the light in an eye is not background
    if size.any():
        # background is flat and has the same colour everywhere; white clothes have shadows. "More" also takes patches that are less sure
        core = ndi.binary_erosion(gone, iterations=2)  # in a small gap the soft rim would weigh too much
        many = lambda what: np.bincount(lab[what], minlength=count + 1)
        flat_ = np.where(many(core) > 0, many(core & (far <= 4)) / np.maximum(many(core), 1), 1)
        sure = flat_ >= SURE * max(0, 1 - max(0, reach - 30) / 60)
        if (sure & (size > 0)).any():
            size[~sure] = 0
    gone = (size > 0)[lab]
    if not gone.any():
        raise store.Problem("No background was found in the marked part. Raise \"How much to remove\", or use Erase.")
    # the soft rim: part background, part line. The background is taken out of its colour too, so no light edge stays
    away, near = ndi.distance_transform_edt(~gone), m & ~gone & (alpha > 0)
    rim = near & (away <= 3)
    inside = ~gone & (alpha > 128) & (away > 3) & (away <= 7)
    keep = np.ones(alpha.shape, np.float32)
    keep[gone] = 0
    if inside.any() and rim.any():
        at = ndi.distance_transform_edt(~inside, return_distances=False, return_indices=True)
        line = rgb[at[0], at[1]]
        want = line - colour
        share = ((rgb - colour) * want).sum(-1) / np.maximum((want ** 2).sum(-1), 1)
        share = np.where((want ** 2).sum(-1) < 900, 1, share.clip(0, 1))
        keep[rim] = share[rim]
        clean = ((rgb - colour * (1 - keep[..., None])) / np.maximum(keep[..., None], .05)).clip(0, 255)
        rgb = np.where((rim & (keep > .05))[..., None], clean, rgb)
    alpha = alpha * keep
    if solid:
        k = alpha[..., None] / 255
        rgb, alpha = rgb * k + 255 * (1 - k), np.where(m, 255, alpha)
    new = np.dstack([rgb, alpha]).round().clip(0, 255).astype(np.uint8)
    whole[part] = np.where(m[..., None], new, whole[part])
    return Image.fromarray(whole, "RGBA")


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG", compress_level=1)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def trim(im):
    """Without the empty margin of the editing canvas, and without crumbs left by rubbing out: they would spoil the cut line."""
    px = np.array(im)
    lab, n = ndi.label(px[..., 3] > 8)
    if n > 1:
        size = np.bincount(lab.ravel())
        size[0] = 0
        px[(size < size.max() * .0005)[lab] & (lab > 0), 3] = 0
        im = Image.fromarray(px, "RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        raise store.Problem("The picture is empty.")
    return im.crop(box)
