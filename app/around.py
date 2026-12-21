"""A wallpaper around a picture as it is: the character, or a whole picture with its background, stays exactly the same, and the model draws the rest of the scene to the edges."""
import os

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ndi

import gaps
import group
import heads

HEAD = {"thigh": .27, "upper": .4, "face": .7}  # how much of the height the square around the head takes
OTHERS = "(person, people, crowd, extra person, extra arms, extra legs, floating objects:1.2), (cape, veil, hood, loose fabric, cloth on floor:1.1), (animal ears, cat ears, bear ears, horns, extra hat, wings, tail:1.3), (watermark, signature, artist name, web address, text:1.3)"


def solid(im):
    return not isinstance(im, group.Group) and _solid(im)


def _solid(im):
    return im.mode != "RGBA" or im.getchannel("A").getextrema()[0] > 250


def lay(im, w, h, shot, place):
    """The picture in its place on an empty page of w x h. -> RGBA; transparent is what has to be drawn. place: the middle, 0 to 1"""
    if isinstance(im, group.Group):  # several figures
        return im.lay(w, h, shot)
    whole, im = solid(im), im.convert("RGBA")
    page = Image.new("RGBA", (w, h))
    if whole:  # it fills the height or the width, and fades into the new part
        k = min(w / im.width, h / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        x, y = min(max(0, round(place * w - im.width / 2)), w - im.width), (h - im.height) // 2
        a, soft = np.full((im.height, im.width), 255.0), max(8, round(min(im.size) * .13))
        ramp = lambda n: (lambda t: t * t * (3 - 2 * t))(np.clip((np.arange(n) + .5) / soft, 0, 1))
        if x > 0:
            a *= ramp(im.width)
        if x + im.width < w:
            a *= ramp(im.width)[::-1]
        if y > 0:
            a *= ramp(im.height)[:, None]
        if y + im.height < h:
            a *= ramp(im.height)[::-1, None]
        im.putalpha(Image.fromarray(a.round().astype(np.uint8)))
        page.paste(im, (x, y))
        return page
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    if shot in HEAD:
        x0, y0, x1, y1 = heads.where(im)[0]
        k = max(HEAD[shot] * h / max(1, x1 - x0), min(w * .9 / im.width, h * .93 / im.height))
        k = min(k, 3.2 * h / im.height)
        middle, top = (x0 + x1) / 2 * k, max(h * .04, h - im.height * k)
        top = min(top, h * .04 + max(0, h * .1 - (y0 * k)))
        top = max(top, h - im.height * k)
    else:
        k = min(w * .92 / im.width, h * (.62 if shot == "far" else .94) / im.height)
        middle, top = im.width * k / 2, h * .975 - im.height * k
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    x = place * w - middle
    if im.width <= w:
        x = min(max(w * .01, x), w * .99 - im.width)
    page.paste(im, (round(x), round(top)))
    return page


def save(im, folder, name, w, h, shot, place, tag):
    """What the engine needs in one size: the picture, how much of it is kept, and what may be drawn. -> the three file names"""
    page = lay(im, w, h, shot, place)
    a = np.asarray(page.getchannel("A"))
    if solid(im):  # the old picture goes over into the new part little by little; outwards its edge goes on, softly
        iy, ix = ndi.distance_transform_edt(a == 0, return_distances=False, return_indices=True)
        rgb = Image.fromarray(np.asarray(page.convert("RGB"))[iy, ix])
        wide = Image.composite(rgb, rgb.filter(ImageFilter.GaussianBlur(min(w, h) * .03)), Image.fromarray(((a > 0) * 255).astype(np.uint8)))
        return _files(wide, a, np.clip((255 - a.astype(int)) * 1.3, 0, 255), folder, name, tag)
    free = a < 250
    reach = max(3, round(min(w, h) / 1000 * 5))
    free = ndi.binary_dilation(free, iterations=reach)  # a little under the rim, so the scene goes right up to the outline
    iy, ix = ndi.distance_transform_edt(a < 128, return_distances=False, return_indices=True) if (a >= 128).any() else np.indices(a.shape)
    rgb = np.asarray(page.convert("RGB"))[iy, ix]  # the rim keeps the colour of the figure
    return _files(Image.fromarray(rgb), a, free * 255, folder, name, tag)


def _files(rgb, a, free, folder, name, tag):
    files = [f"{name}_{what}{tag}.png" for what in ("keep", "hold", "free")]
    rgb.save(os.path.join(folder, files[0]), compress_level=1)
    Image.fromarray(a).convert("RGB").save(os.path.join(folder, files[1]), compress_level=1)
    Image.fromarray(free.astype(np.uint8)).convert("RGB").save(os.path.join(folder, files[2]), compress_level=1)
    return files


def graph(g, j, folder, im, base, place):
    """g: a copy of the standard graph, base: the size in which the model draws, im: the picture"""
    (bw, bh), n = base, j["id"]
    im = im if solid(im) or isinstance(im, group.Group) else gaps.clean(im) or im
    N = lambda c, **i: {"class_type": c, "inputs": i}
    out = {k: g[k] for k in ("3", "4", "10", "11", "17")}
    out["10"]["inputs"]["text"], out["11"]["inputs"]["text"] = j["full"], j["full_negative"]
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    out["85"] = N("DifferentialDiffusion", model=["3", 0], strength=1.0)

    def drawn(at, image, w, h, tag, denoise, steps):
        """Draws the free part, and lays the picture over it again."""
        keep, hold, free = save(im, folder, n, w, h, j["shot"], place, tag)
        out[at + "1"], out[at + "2"], out[at + "3"] = N("LoadImage", image=keep), N("LoadImageMask", image=hold, channel="red"), N("LoadImageMask", image=free, channel="red")
        start = [at + "1", 0]
        if image:
            out[at + "4"] = N("ImageCompositeMasked", destination=image, source=[at + "1", 0], x=0, y=0, resize_source=False, mask=[at + "2", 0])
            start = [at + "4", 0]
        out[at + "5"] = N("VAEEncode", pixels=start, vae=["3", 2])
        out[at + "6"] = N("SetLatentNoiseMask", samples=[at + "5", 0], mask=[at + "3", 0])
        sampler = "13" if not image else "73"
        out[sampler] = N("KSampler", model=["85", 0], positive=["10", 0], negative=["11", 0], latent_image=[at + "6", 0], **{**how, "steps": steps}, seed=j["seed"], denoise=denoise)
        out[at + "7"] = N("VAEDecode", samples=[sampler, 0], vae=["3", 2])
        return over(at, [at + "7", 0])

    def over(at, image):
        out[at + "8"] = N("ImageCompositeMasked", destination=image, source=[at + "1", 0], x=0, y=0, resize_source=False, mask=[at + "2", 0])
        return [at + "8", 0]
    put = lambda image, name: N("SaveImage", images=image, filename_prefix=f"{n}/{name}")
    if j["phase"] == "finish":
        out["71"] = N("LoadImage", image=f"{n}/{j['draft']} [output]")
        image = ["71", 0]
    else:
        image = drawn("30", None, bw, bh, "", .92 if solid(im) else 1.0, how["steps"])
        if j["phase"] == "draft":
            out["70"] = put(image, "draft")
            del out["17"]
            return out
    mw, mh = round(bw * 1.5 / 8) * 8, round(bh * 1.5 / 8) * 8
    out["18"] = N("ImageUpscaleWithModel", upscale_model=["17", 0], image=image)
    out["19"] = N("ImageScale", image=["18", 0], upscale_method="lanczos", width=mw, height=mh, crop="disabled")
    last = drawn("31", ["19", 0], mw, mh, "2", .38, 24)
    if j["w"] * j["h"] > mw * mh * 1.15:
        out["76"] = N("ImageUpscaleWithModel", upscale_model=["17", 0], image=last)
        last = ["76", 0]
    out["77"] = N("ImageScale", image=last, upscale_method="lanczos", width=j["w"], height=j["h"], crop="disabled")
    keep, hold, _ = save(im, folder, n, j["w"], j["h"], j["shot"], place, "3")
    out["321"], out["322"] = N("LoadImage", image=keep), N("LoadImageMask", image=hold, channel="red")
    out["37"] = put(over("32", ["77", 0]), "wall")
    return out
