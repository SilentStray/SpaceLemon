"""Puts the shots of a story together: the camera, the words, cuts and fades, as one MP4. It uses only the processor, so it works on every computer."""
import os
from fractions import Fraction

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RATE, OUT, SMALL = 24, (1920, 1080), (960, 540)  # SMALL: a quick preview
FADE, ROOM = .5, .12  # seconds of a fade; how much of the picture the camera has to move in


def _font(size):
    for f in ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", f), size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def wrap(text, long, wide):
    """Rows no longer than `wide`. long: how long a text is"""
    rows = []
    for w in text.split():
        if rows and long(rows[-1] + " " + w) <= wide:
            rows[-1] += " " + w
        else:
            rows.append(w)
    return rows


def lettering(text, title=False, out=OUT):
    """The words over the picture: (colours, how much of them is seen), or None."""
    if not text:
        return None
    k = out[1] / 1080
    size, most = (round(104 * k), 3) if title else (round(50 * k), 2)
    while True:
        f = _font(size)
        rows = wrap(text, f.getlength, out[0] * .8)
        if size <= 28 * k or len(rows) <= most and all(f.getlength(r) <= out[0] * .9 for r in rows):
            break
        size -= 4
    im, high = Image.new("RGBA", out), size * 1.28
    d, y = ImageDraw.Draw(im), out[1] * .68 - high * len(rows) / 2 if title else out[1] - 62 * k - high * len(rows)
    for r in rows:
        d.text(((out[0] - f.getlength(r)) / 2, y), r, font=f, fill="#ffffff", stroke_width=max(2, size // 11), stroke_fill="#1b1626")
        y += high
    return im.convert("RGB"), im.getchannel("A")


def lay(im, words, much):
    if words and much > 0:
        im.paste(words[0], (0, 0), words[1] if much >= 1 else words[1].point(lambda v: round(v * much)))


def view(camera, at, size):
    """The part of the picture the camera sees, at 0..1 of the shot. Not in whole pixels, so it glides."""
    w, h = size
    k = min(w / OUT[0], h / OUT[1])
    e = .35 * at + .65 * at * at * (3 - 2 * at)  # begins and ends softly
    z = 1 - ROOM * {"in": e, "out": 1 - e, "still": 0}.get(camera, 1)
    a, b = OUT[0] * k * z, OUT[1] * k * z
    x = (w - a) * {"left": 1 - e, "right": e}.get(camera, .5)
    y = (h - b) * {"up": 1 - e, "down": e}.get(camera, .35)
    return x, y, x + a, y + b


class Shot:
    """Any moment of one shot as a picture."""
    def __init__(self, x, out=OUT):
        self.long, self.camera, self.words, self.last, self.out = x["seconds"], x["camera"], lettering(x["caption"], False, out), (None, None), out
        self.quiet = [0, 0]  # seconds without words, at the start and the end: while one shot fades into the other
        if x["folder"]:  # drawings, named by their place in time: 16 places a second
            self.rows = sorted((int(f[:-4]) / 16, os.path.join(x["folder"], f)) for f in os.listdir(x["folder"]) if f.endswith(".jpg"))
        else:
            self.rows = [(0, x["picture"])]

    def at(self, t):
        p = [f for a, f in self.rows if a <= t + 1e-6][-1]
        if self.last[0] != p:
            with Image.open(p) as im:
                self.last = p, im.convert("RGB")
        im = self.last[1]
        out = im.resize(self.out, Image.BICUBIC, box=view(self.camera, min(1, t / self.long), im.size))
        lay(out, self.words, min(1, (t - self.quiet[0]) / .25, (self.long - self.quiet[1] - t) / .2))
        return out


def pictures(p, out=OUT):
    """Every picture of the film, one after the other."""
    shots, title = [Shot(x, out) for x in p["shots"]], lettering(p["title"], True, out)
    for a, b, x in zip(shots, shots[1:], p["shots"]):
        if x["fade"]:
            a.quiet[1] = b.quiet[0] = FADE
    start = 0
    for i, x in enumerate(shots):
        n, last = round(x.long * RATE), i + 1 == len(shots)
        soft = round(FADE * RATE) if p["shots"][i]["fade"] and not last else 0
        for k in range(start, n):
            im, left = x.at(k / RATE), n - k
            if left <= soft:  # the next one is there already
                im = Image.blend(im, shots[i + 1].at((soft - left) / RATE), 1 - left / (soft + 1))
            if not i:
                t = k / RATE
                lay(im, title, min(1, t / .4, (min(2.6, x.long) - t) / .4))
            dark = min(1 if i else (k + 1) / RATE / .5, left / RATE / .6 if last else 1)
            yield Image.blend(Image.new("RGB", out), im, dark) if dark < 1 else im
        x.last, start = (None, None), soft


def make(p, to, say=lambda part: None, stopped=lambda: False, size=OUT):
    """p: title and shots, each with seconds, camera, caption, fade, folder (its drawings) or picture. -> seconds"""
    import av
    whole, n = sum(x["seconds"] for x in p["shots"]) * RATE, 0
    with av.open(to, "w", format="mp4", options={"movflags": "+faststart"}) as out:
        v = out.add_stream("libx264", rate=RATE, options={"crf": "16", "preset": "medium"} if size == OUT else {"crf": "20", "preset": "veryfast"})
        v.width, v.height = size
        v.pix_fmt = "yuv420p"
        v.codec_context.time_base = Fraction(1, RATE)
        for a in ("color_range", "color_primaries", "color_trc", "colorspace"):  # so every player shows the same colours
            setattr(v.codec_context, a, 1)
        for n, im in enumerate(pictures(p, size), 1):
            if stopped():
                raise InterruptedError
            f = av.VideoFrame.from_ndarray(np.asarray(im), format="rgb24").reformat(format="yuv420p", dst_colorspace=1, dst_color_range=1)
            f.pts = n - 1
            out.mux(v.encode(f))
            if n % 12 == 0:
                say(min(1, n / whole))
        out.mux(v.encode())
    return n / RATE
