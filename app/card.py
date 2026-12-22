"""The character card: one page with a character from the front, the side and the back, four expressions, their colours and a short profile."""
import os
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

import face
import mix
import pick
import pose
import store
import style
import wardrobe
import wear

TO = os.path.join(store.HOME, "Character cards")
W, H, MIDDLES = 1536, 1024, (290, 768, 1246)  # where the three figures stand in the drawing
VIEWS = ("Front", "Side", "Back")
FACES = (("Happy", "happy, open mouth, :d"), ("Angry", "angry, frown, clenched teeth, v-shaped eyebrows"), ("Surprised", "surprised, wide-eyed, open mouth, raised eyebrows"), ("Shy", "embarrassed, blush, looking away, wavy mouth"))
GOOD = "thick outlines, masterpiece, best quality, amazing quality"
MILD = "(nsfw, nude, underwear, cleavage:1.2)"  # a card is there to be shown to others
HAT = re.compile(r"\b(?:hat|cap|helmet|crown|hood|headband|bandana|goggles|tiara|beret|headdress|circlet|turban|headscarf|headwear|ribbon|veil)\b", re.I)
AGE = re.compile(r"\b(?:age|aged)\b\W{0,3}(\d{1,3})\b|\b(\d{1,3})\W{0,2}(?:years?\b|yrs?\b|y/?o\b)", re.I)


def words(r):
    """The words on the card: name, a line under it, and the profile."""
    clean = lambda x, n: re.sub(r"[ \t]+", " ", str(x or "")).strip()[:n]
    out = {"name": clean(r.get("name"), 40), "line": clean(r.get("line"), 60), "profile": "\n".join(x.strip() for x in clean(r.get("profile"), 600).splitlines() if x.strip())}
    if not out["name"]:
        raise store.Problem("The card needs a name.")
    text = " ".join(out.values())
    if store.YOUNG.search(text) or any(int(a or b) < 18 for a, b in AGE.findall(text)):
        raise store.Problem("The characters in this app are adults only, so the card can't say that somebody is under 18.")
    return out


def _of(f):
    x = next((x for x in store.library() if x["f"] == f), None)
    if not x:
        raise store.Problem("This picture is not in Characters any more.")
    p = store.prompt_of(f)
    if not p.get("prompt"):
        raise store.Problem("The prompt of this picture is not known, so there is nothing to make a card from. Make a new version of it first.")
    return x, p, pick.cut(p["prompt"], x["theme"], x["rating"])


def _worn(x, p, c):
    """What the character wears on the card. Above PG it is an outfit of the theme."""
    if x["rating"] == "sfw" and c["clothes"]:
        return [mix.bare(y) for y in c["clothes"]]
    return wardrobe.tags(wardrobe.invent(x["theme"], store.man(p["prompt"]), x["name"]))


def start(f):
    """What the card says when nothing is changed."""
    x, p, c = _of(f)
    look = [mix.bare(y) for y in c["look"]]
    say = lambda what: ", ".join(re.sub(rf"\s*\b{what}\b", "", y).strip() or y for y in look if re.search(rf"\b{what}\b", y))
    hair, eyes = say("hair"), say("eyes")
    more = [y for y in look if re.search(r"braid|ponytail|bun\b|twintails|bob cut|updo|beard|stubble|mustache", y) and "hair" not in y]
    lines = [("Hair", ", ".join(y for y in (hair, *more) if y)), ("Eyes", eyes), ("Outfit", ", ".join(_worn(x, p, c)[:6]))]
    return {"name": x["name"], "line": x["theme"].replace("_", " ").capitalize(), "profile": "\n".join(f"{a}: {b}" for a, b in lines if b)}


def job(r):
    f = str(r.get("f") or "")
    x, p, c = _of(f)
    said, him = words(r), store.man(p["prompt"])
    worn, look = _worn(x, p, c), ", ".join(y for y in c["look"] if mix.bare(y).lower() not in pick.WHO)
    who = "1boy, adult male, adult man, (mature male:1.1)" if him else "1girl, adult female, adult woman, (mature female:1.1)"
    negative = f"{MILD}, {store.AGE_NEGATIVE}, {store.negative()}"
    full = (f"(turnaround, character sheet, multiple views:1.2), {who}, {look}, ({', '.join(worn)}:1.1), (full body:1.2), from front, from side, from behind, standing, arms at sides, straight-on, "
            f"(white background, plain background, simple background:1.5), {GOOD}")
    hats = [y for y in worn if HAT.search(y)]
    faces = [[n, f"({'1boy' if him else '1girl'}, solo:1.5), {who[6:].strip(', ')}, (portrait, head and shoulders:1.2), straight-on, ({e}:1.25), {', '.join([look, *worn[:4], *[y for y in hats if y not in worn[:4]]])}, (white background, plain background, simple background:1.5), {GOOD}"]
             for n, e in FACES]
    if store.YOUNG.search(store.booru(full)):
        raise store.Problem("The prompt has a word for a child or teenager. These characters are adults only, so take it out.")
    return {"kind": "card", "library": store.current()["id"], "old": f, "sheet": "", "theme": x["theme"], "rating": "sfw", "title": x["name"], "stem": "card", "mode": "card", "said": said, "hero": x["rating"] == "sfw",
            "style": style.known(p.get("style")), "prompt": p["prompt"], "common": "", "negative": "", "full": full, "full_negative": "(close-up, portrait, inset, color palette, chart, weapon, holding:1.2), " + negative,
            "faces": faces, "faces_negative": "(close-up, cropped head, full body, hands, multiple views:1.2), " + ("" if hats else "(helmet, hat, headwear:1.2), ") + negative, "worn": worn}


def ready(model):
    if not os.path.isfile(os.path.join(store.ENGINE, "models", "controlnet", pose.MODEL)):
        raise store.Problem("A character card needs the model for poses. Open Advanced, press Set up models, and tick Poses.")
    if not face.ready(model):
        raise store.Problem("A character card needs the part \"Faces and clothes\", and an SDXL model. Get it in Advanced, under Set up models.")


def _figures():
    """The stick figures from the front, the side and the back."""
    at = lambda c, *q: [None if v is None else ((c + v[0]) / W, v[1] / H) for v in q]
    f, s, b = MIDDLES
    front = at(f, (0, 150), (0, 235), (-60, 238), (-82, 362), (-98, 480), (60, 238), (82, 362), (98, 480), (-38, 500), (-42, 710), (-44, 915), (38, 500), (42, 710), (44, 915), (-15, 135), (15, 135), (-32, 147), (32, 147))
    side = at(s, (-46, 152), (4, 235), (2, 240), (14, 365), (2, 482), (8, 240), (16, 365), (0, 482), (2, 500), (-6, 710), (4, 915), (8, 500), (2, 710), (14, 915), None, (-32, 134), None, (8, 145))
    back = at(b, None, (0, 235), (60, 238), (82, 362), (98, 480), (-60, 238), (-82, 362), (-98, 480), (38, 500), (42, 710), (44, 915), (-38, 500), (-42, 710), (-44, 915), None, None, (30, 147), (-30, 147))
    page = np.zeros((H, W, 3), np.uint8)
    for p in (front, side, back):
        page = np.maximum(page, np.asarray(pose.draw({"points": p}, W, H)))
    return Image.fromarray(page)


def file(j, what, folder):
    return os.path.join(folder, f"{j['id']}_{what}.png")


def prepare(j, folder):
    """The pictures the engine follows: the pose, the face, and the clothes when they may be shown."""
    os.makedirs(folder, exist_ok=True)
    _figures().save(file(j, "pose", folder))
    src = face.source(j["title"], "" if j["style"] else j["old"])
    j["has_face"] = bool(src) and face.picture(src, file(j, "face", folder))
    if j["hero"]:
        wear.picture(store.sticker_path(j["old"]), file(j, "clothes", folder))


def graph(g, j, folder, extra):
    """extra: words of the LoRAs, which are in j['full'] already"""
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    out = {k: g[k] for k in ("3", "4", "10", "11", "17")}
    ease = style.ease(j.get("style"))
    text = lambda t: {"class_type": "CLIPTextEncode", "inputs": {"text": t, "clip": ["4", 0]}}
    out["10"], out["11"] = text(j["full"]), text(j["full_negative"])
    out["201"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face.MODEL}}
    out["202"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": face.READER}}

    def follow(n, what, weight, model):
        if not os.path.isfile(file(j, what, folder)):
            return model
        out[n] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}_{what}.png"}}
        out[n + "1"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": model, "ipadapter": ["201", 0], "image": [n, 0], "clip_vision": ["202", 0], "weight": weight * ease, "weight_type": "linear",
                                                                    "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}}
        return [n + "1", 0]

    def sample(n, model, positive, negative, w, h):
        out[n + "2"] = {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}}
        out[n + "3"] = {"class_type": "KSampler", "inputs": {"model": model, "positive": positive, "negative": negative, "latent_image": [n + "2", 0], **how, "seed": j["seed"], "denoise": 1.0}}
        out[n + "4"] = {"class_type": "VAEDecode", "inputs": {"samples": [n + "3", 0], "vae": ["3", 2]}}
        return [n + "4", 0]
    out["100"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": pose.MODEL}}
    out["101"] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}_pose.png"}}
    out["102"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["10", 0], "negative": ["11", 0], "control_net": ["100", 0], "image": ["101", 0],
                                                                      "strength": .3 if j.get("style") == "chibi" else .75, "start_percent": 0.0, "end_percent": .8, "vae": ["3", 2]}}
    model = follow("62", "clothes", .4, follow("60", "face", .3, ["3", 0]))
    image = sample("7", model, ["102", 0], ["102", 1], W, H)
    out["18"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["17", 0], "image": image}}
    out["19"] = {"class_type": "ImageScaleBy", "inputs": {"upscale_method": "lanczos", "scale_by": .5, "image": ["18", 0]}}
    out["29"] = g["29"]  # the small faces get more detail
    out["28"] = {"class_type": "UltralyticsDetectorProvider", "inputs": {"model_name": "bbox/face_yolov8m.pt"}}
    out["26"] = text(re.sub(r"\((?:turnaround|full body)[^()]*\), |from front, from side, from behind, standing, arms at sides, ", "", j["full"]))
    out["29"]["inputs"].update(image=["19", 0], positive=["26", 0], negative=["11", 0], bbox_detector=["28", 0], bbox_threshold=.5, seed=j["seed"], denoise=.35, guide_size=640.0, max_size=1024.0)
    out["37"] = {"class_type": "SaveImage", "inputs": {"images": ["29", 0], "filename_prefix": j["id"] + "/views"}}
    model = ["3", 0]
    if os.path.isfile(file(j, "face", folder)):
        out["641"] = {"class_type": "IPAdapterAdvanced", "inputs": {**out["601"]["inputs"], "model": ["3", 0], "weight": .6 * ease}}
        model = ["641", 0]
    for i, (_, t) in enumerate(j["faces"]):
        a, b = style.put(j.get("style"), t, j["faces_negative"])
        out[f"8{i}0"], out[f"8{i}1"] = text(extra(a)), text(b)
        out[f"37{i}"] = {"class_type": "SaveImage", "inputs": {"images": sample(f"8{i}", model, [f"8{i}0", 0], [f"8{i}1", 0], 832, 832), "filename_prefix": f"{j['id']}/face{i}"}}
    return out


# ---------------------------------------------------------------- the page
def white(im):
    """The page of a drawing is often a little grey."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    rim = np.concatenate([a[:6].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    level = np.median(rim, 0)
    if level.min() < 200:  # not a white page
        return im.convert("RGB")
    return Image.fromarray(np.clip(a * (255 / level), 0, 255).astype(np.uint8))


def figures(im):
    """The three figures, cut apart. None for one that is not there."""
    a = np.asarray(im.convert("L"))
    h, w = a.shape
    lab, _ = ndi.label(ndi.binary_dilation(a < 243, np.ones((3, 3)), 2), np.ones((3, 3)))
    boxes, out = ndi.find_objects(lab), []
    for m in MIDDLES:
        x = m * w / W
        near = [(abs((b[1].start + b[1].stop) / 2 - x), i) for i, b in enumerate(boxes, 1) if b[0].stop - b[0].start > h * .55 and b[1].start < x < b[1].stop]
        if not near:
            out.append(None)
            continue
        i = min(near)[1]
        b = boxes[i - 1]
        part = np.asarray(im.convert("RGB"))[b].copy()
        part[lab[b] != i] = 255
        out.append(Image.fromarray(part))
    return out


def colours(im, n=6):
    """The main colours of a figure on white, the most used first."""
    im = im.convert("RGB")
    im.thumbnail((400, 400))
    a = np.asarray(im)
    px = a[(a.min(-1) < 235) & (a.max(-1) > 45)]  # neither the page nor the outlines
    if len(px) < 50:
        return []
    lab = cv2.cvtColor(px[None], cv2.COLOR_RGB2LAB)[0].astype(np.float32)
    cv2.setRNGSeed(1)
    _, which, mid = cv2.kmeans(lab, min(14, len(px) // 4), None, (3, 30, .5), 3, cv2.KMEANS_PP_CENTERS)
    out = []
    for i in sorted(range(len(mid)), key=lambda i: -(which == i).sum() * (1 + np.hypot(*(mid[i][1:] - 128)) / 25)):  # a small bright part counts more than grey
        if all(np.linalg.norm(mid[i] - o) > 30 for o in out):
            out.append(mid[i])
    for i in sorted(range(len(mid)), key=lambda i: -(which == i).sum()):  # somebody in few colours: finer steps
        if len(out) < n and all(np.linalg.norm(mid[i] - o) > 15 for o in out):
            out.append(mid[i])
    return [tuple(int(v) for v in cv2.cvtColor(np.uint8([[np.clip(o, 0, 255)]]), cv2.COLOR_LAB2RGB)[0, 0]) for o in out[:n]]


def font(size, bold=False):
    for f in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", f), size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _fit(text, size, wide, bold=False):
    while size > 14 and font(size, bold).getlength(text) > wide:
        size -= 2
    return font(size, bold)


def _lines(text, f, wide):
    out = []
    for row in text.splitlines():
        now = ""
        for w in row.split():
            while f.getlength(w) > wide:  # one very long word
                k = next(k for k in range(len(w), 0, -1) if f.getlength(w[:k]) <= wide)
                out += [now] if now else []
                out.append(w[:k])
                now, w = "", w[k:]
            if now and f.getlength(now + " " + w) > wide:
                out.append(now)
                now = w
            else:
                now = (now + " " + w).strip()
        out.append(now)
    return out


def page(said, views, faces, hero):
    """The card itself. views: 3 figures, faces: [(name, picture)], hero: a cut-out picture or None"""
    PW, PH, M, G = 2400, 1500, 50, 30
    seen = [v for v in views if v]
    main = colours(seen[0] if seen else hero.convert("RGB"))
    strong = max(main, key=lambda c: (max(c) - min(c)) * (1 if sum(c) < 600 else .5), default=(90, 90, 120))
    dark = tuple(round(v * .38 + 14) for v in strong)
    pale = tuple(round(v * .16 + 255 * .84) for v in strong)
    im = Image.new("RGB", (PW, PH), pale)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, PW, 170), fill=dark)
    d.rectangle((0, 170, PW, 180), fill=strong)
    name = _fit(said["name"], 96, PW * .6, True)
    d.text((M, 88), said["name"], font=name, fill="white", anchor="lm")
    if said["line"]:
        d.text((PW - M, 92), said["line"], font=_fit(said["line"], 46, PW * .32), fill=pale, anchor="rm")

    def panel(x, y, w, h):
        d.rounded_rectangle((x, y, x + w, y + h), 26, fill="white")

    def put(pic, x, y, w, h, foot=True):
        k = min(w / pic.width, h / pic.height)
        pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.LANCZOS)
        at = (round(x + (w - pic.width) / 2), round(y + (h - pic.height) / (1 if foot else 2)))
        im.paste(pic, at, pic if pic.mode == "RGBA" else None)
    top, low = 180 + G, PH - M
    lw = 640
    panel(M, top, lw, low - top)
    big = hero or (seen[0] if seen else None)
    if big:
        put(big, M + 24, top + 24, lw - 48, low - top - 48, False)
    x, vw, vh = M + lw + G, 1130, 790
    panel(x, top, vw, vh)
    k = min(min((vw / 3 - 26) / v.width for v in seen), min((vh - 96) / v.height for v in seen)) if seen else 1  # all three at the same scale
    for i, v in enumerate(views):
        mid = x + vw * (i + .5) / 3
        d.text((mid, top + vh - 32), VIEWS[i], font=font(28, True), fill=dark, anchor="mm")
        if v:
            put(v, mid - v.width * k / 2, top + vh - 68 - v.height * k, v.width * k, v.height * k)
    ix = x + vw + G
    iw = PW - M - ix
    panel(ix, top, iw, vh)
    d.text((ix + 28, top + 26), "Colours", font=font(32, True), fill=dark)
    r = 56
    for i, c in enumerate(main):
        cx, cy = ix + iw * (i % 3 + .5) / 3, top + 128 + i // 3 * 158
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c, outline=tuple(max(0, v - 45) for v in c), width=3)
        d.text((cx, cy + r + 20), "#%02X%02X%02X" % c, font=font(20), fill=(110, 110, 118), anchor="mm")
    y = top + 128 + ((len(main) + 2) // 3) * 158 - 30
    d.text((ix + 28, y), "Profile", font=font(32, True), fill=dark)
    y += 54
    size = 30
    while size > 16 and len(_lines(said["profile"], font(size), iw - 56)) * size * 1.36 > top + vh - 24 - y:
        size -= 1
    f, b = font(size), font(size, True)
    for row in said["profile"].splitlines():
        head, colon, _ = row.partition(":")
        for i, line in enumerate(_lines(row, f, iw - 60)):
            at = ix + 28
            if i == 0 and colon and len(head) < 24 and line.startswith(head + ":"):
                d.text((at, y), head + ":", font=b, fill=dark)
                at, line = at + b.getlength(head + ": "), line[len(head) + 1:].strip()
            d.text((at, y), line, font=f, fill=(48, 48, 56))
            y += round(size * 1.36)
    fy, n = top + vh + G, max(1, len(faces))
    fh = low - fy
    fw = (PW - M - x - 20 * (n - 1)) / n
    for i, (what, pic) in enumerate(faces):
        fx = round(x + i * (fw + 20))
        box = (round(fw), fh)
        k = max(box[0] / pic.width, box[1] / pic.height)
        pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
        cut = ((pic.width - box[0]) // 2, (pic.height - box[1]) // 4)
        pic = pic.crop((*cut, cut[0] + box[0], cut[1] + box[1]))
        mask = Image.new("L", box, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, box[0] - 1, box[1] - 1), 26, fill=255)
        im.paste(pic, (fx, fy), mask)
        t = font(26, True)
        tw = t.getlength(what)
        d.rounded_rectangle((fx + 16, low - 58, fx + 16 + tw + 32, low - 16), 21, fill=dark)
        d.text((fx + 32, low - 37), what, font=t, fill="white", anchor="lm")
    return im


def compose(j, folder):
    """Makes the page from the drawings. Called again when only the words change."""
    load = lambda f: white(Image.open(os.path.join(folder, f)))
    views = figures(load(j["views"]))
    hero = None
    if j["hero"]:
        try:
            with Image.open(store.sticker_path(j["old"])) as im:
                im = im.convert("RGBA")
            if not wear.scenic(im):
                box = im.getchannel("A").getbbox()
                hero = im.crop(box) if box else None
                if hero:
                    hero.thumbnail((1400, 1400), Image.LANCZOS)
        except (OSError, store.Problem):  # the picture is gone: the front view takes its place
            pass
    page(j["said"], views, [(n, load(f)) for (n, _), f in zip(j["faces"], j["face_files"])], hero).save(os.path.join(folder, "card.png"))
    gone = [VIEWS[i].lower() for i, v in enumerate(views) if not v]
    return "card.png", f"The view from the {' and the '.join(gone)} did not come out. Press Retry for another drawing." if gone else ""


def keep(j, src):
    os.makedirs(TO, exist_ok=True)
    n, name = 1, re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", j["said"]["name"]).strip(" .") or "Character"
    p = os.path.join(TO, name + ".png")
    while os.path.exists(p):
        n += 1
        p = os.path.join(TO, f"{name} ({n}).png")
    with Image.open(src) as im:
        im.convert("RGB").save(p + ".part", "PNG")
    os.replace(p + ".part", p)
    return p
