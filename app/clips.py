"""Animations as ordinary files for other programs and websites: MP4 and GIF. An MP4 can't be see-through, so it gets a background."""
import os
from fractions import Fraction

import numpy as np
from PIL import Image, ImageOps

import export
import store

SHAPES = {"": None, "square": (1, 1), "tall": (9, 16), "post": (4, 5), "wide": (16, 9)}
RATE = 48  # pictures a second in an MP4: hand-drawn timing has steps of a sixteenth of a second


def drawings(path):
    """Every drawing of an animation with how long it stays, in milliseconds."""
    out = []
    with Image.open(path) as im:
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            one = im.convert("RGBA")
            out.append((one, im.info.get("duration") or 83))
    return out


def canvas(size, shape, height):
    """(width, height) of the film, and the size of the character on it."""
    w, h = size
    if not SHAPES[shape]:
        k = height / h
        return (max(2, round(w * k / 2) * 2), max(2, round(height / 2) * 2)), (max(1, round(w * k)), max(1, round(height)))
    a, b = SHAPES[shape]
    H = round(height / 2) * 2
    W = round(height * a / b / 2) * 2
    k = min(W * .94 / w, H * .94 / h)
    return (W, H), (max(1, round(w * k)), max(1, round(h * k)))


def backdrop(size, back):
    """back: '#rrggbb', or a picture on this computer that fills the film. '': see-through."""
    if not back:
        return None
    if back.startswith("#"):
        return Image.new("RGBA", size, back)
    if not os.path.isfile(back):
        raise store.Problem("The picture for the background was not found.")
    try:
        with Image.open(back) as im:
            return ImageOps.fit(ImageOps.exif_transpose(im).convert("RGBA"), size, Image.LANCZOS)
    except OSError:
        raise store.Problem("That background picture can't be opened.") from None


def frames(path, shape, height, back):
    rows = drawings(path)
    size, inner = canvas(rows[0][0].size, shape, height)
    behind = backdrop(size, back)
    for one, ms in rows:
        page = behind.copy() if behind else Image.new("RGBA", size)
        fig = one.resize(inner, Image.LANCZOS)
        page.alpha_composite(fig, (max(0, (size[0] - inner[0]) // 2), max(0, size[1] - inner[1] - (round(size[1] * .03) if SHAPES[shape] else 0))))
        yield page, ms


def mp4(path, to, shape, height, back, times):
    import av
    pics = [(np.asarray(p.convert("RGB")), ms) for p, ms in frames(path, shape, height, back or "#ffffff")]
    with av.open(to, "w", format="mp4", options={"movflags": "+faststart"}) as film:
        v = film.add_stream("libx264", rate=RATE, options={"crf": "14", "preset": "slow"})
        v.height, v.width = pics[0][0].shape[:2]
        v.pix_fmt = "yuv420p"
        v.codec_context.time_base = Fraction(1, RATE)
        for a in ("color_range", "color_primaries", "color_trc", "colorspace"):  # so every player shows the same colours
            setattr(v.codec_context, a, 1)
        at, n = 0.0, 0
        for _ in range(times):
            for px, ms in pics:
                at += ms / 1000 * RATE
                while n < round(at):
                    f = av.VideoFrame.from_ndarray(px, format="rgb24").reformat(format="yuv420p", dst_colorspace=1, dst_color_range=1)
                    f.pts = n
                    film.mux(v.encode(f))
                    n += 1
        film.mux(v.encode())


def gif(path, to, shape, height, back):
    pics, stay = zip(*frames(path, shape, height, back))
    n = min(4, len(pics))
    some = Image.new("RGB", (pics[0].width, pics[0].height * n))
    for i in range(n):  # one set of colours for the whole film, so nothing flickers
        some.paste(pics[i * len(pics) // n].convert("RGB"), (0, i * pics[0].height))
    colours, out = some.quantize(255, Image.MEDIANCUT, dither=Image.NONE), []
    for p in pics:
        q = p.convert("RGB").quantize(palette=colours, dither=Image.NONE)
        if not back:
            q.paste(255, mask=p.getchannel("A").point(lambda a: 255 if a < 128 else 0))
        out.append(q)
    out[0].save(to, "GIF", save_all=True, append_images=out[1:], duration=[max(20, round(ms / 10) * 10) for ms in stay], loop=0, disposal=2, optimize=False, **({} if back else {"transparency": 255}))


def run(path, name, r):
    """r: kind (mp4 or gif), shape, height, back, times. -> the file"""
    kind, shape = r.get("kind"), r.get("shape") or ""
    if kind not in ("mp4", "gif") or shape not in SHAPES:
        raise store.Problem("Choose MP4 or GIF.")
    height = min(2160, max(120, int(r.get("height") or 1080)))
    back = str(r.get("back") or "")
    os.makedirs(export.TO, exist_ok=True)
    to = export._free(name, "." + kind)
    tmp = to + ".part"
    try:
        if kind == "mp4":
            mp4(path, tmp, shape, height, back, min(20, max(1, int(r.get("times") or 1))))
        else:
            gif(path, tmp, shape, height, back)
        os.replace(tmp, to)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return to
