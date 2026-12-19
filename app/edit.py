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
