"""A group in one scene. First the empty scene is drawn. Then the people are painted into it, one after the other, from the back to the front (group.py says where they stand):
each one with their own picture as the reference, their own words, and the skeleton of their picture for the pose and the size. What is around them is seen while they are drawn, so light, shadow
and ground belong together. At the end the picture is made larger and every face is redrawn up close, after the face in the person's own picture."""
import os
import re
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageDraw

import detail
import duo
import face
import group
import pose
import store
import wall

FREE, LIKE = .5, .7  # how freely each person is drawn over their figure (from .6 on, swords and coats change), and how closely the reference is followed
UNITE = .22  # when everybody is in: how much of the whole picture is redrawn, for one light over everything
AFTER = .2  # how much of the whole picture is redrawn when it is larger
AGAINST = "(extra people, crowd, multiple views, split screen, border, frame, white outline, sticker, cutout:1.2), (watermark, signature, artist name, text:1.2), (oversaturated, neon palette, limited palette:1.1)"
LIVE = "(ambient lighting, cast shadows, consistent lighting:1.1), depth of field"
NOISE = re.compile(r"^(?:masterpiece|(?:best|amazing|good) quality|absurdres|highres|very aesthetic|full body|wide shot|cowboy shot|adult (?:wo)?man|male focus|looking at viewer)$", re.I)


def person(f, rating):
    """The words of one of them, from their own picture."""
    p = store.prompt_of(f)
    text = wall.drop(store.booru(p.get("prompt") or ""), wall.PLAIN, store.FRAMING, wall.SCENERY, wall.COMPANY, wall.COUNTS, wall.BACKDROP, NOISE)
    if store.YOUNG.search(text):
        raise store.Problem("The prompt of one of these pictures has a word for a child or teenager. These characters are adults only.")
    return {"text": text, "man": store.man(p.get("prompt") or "")}


def crowd(n, one, many):
    return "" if not n else f"1{one}" if n == 1 else f"{n}{many}, multiple {many}" if n < 6 else f"6+{many}, multiple {many}"


def words(j):
    """(for the whole picture, [for each of them], negative)"""
    men = sum(bool(x.get("man")) for x in j["group"])
    who = ", ".join(x for x in (crowd(len(j["group"]) - men, "girl", "girls"), crowd(men, "boy", "boys")) if x)
    back = ", ".join(x for x in (j["empty"], LIVE) if x)
    good = "masterpiece, best quality, amazing quality"
    each = [f"{'1boy, adult male, adult man' if x.get('man') else '1girl, adult female, adult woman, (mature female:1.1)'}, {x.get('text') or ''}, {back}, {good}" for x in j["group"]]
    return f"{who}, adults, group picture, standing on ground, {back}, scenery, detailed background, {good}", each, f"{AGAINST}, {store.AGE_NEGATIVE}, {store.negative('', '')}"


def _file(j, folder, what):
    return os.path.join(folder, f"{j['id']}_{what}.png")


def _square(box, w, h):
    """The part of the page with the whole figure, as square as the page allows: that is how a reference is read."""
    x, y, iw, ih = box
    k = min(max(iw, ih), w, h)
    return {"x": round(min(max(0, x + iw / 2 - k / 2), w - k)), "y": round(min(max(0, y + ih / 2 - k / 2), h - k)), "width": round(k), "height": round(k)}


def _places(j, folder, G, w, h):
    """The files for painting everybody in: their figure, where they go, their skeleton and their reference."""
    G.lay(w, h, j["shot"])

    def one(i):
        f = G.all[i]
        save = lambda im, what: im.convert("RGB").save(_file(j, folder, f"{what}{i}"), compress_level=1)
        a, (x, y, iw, ih) = f["layer"].getchannel("A").point(lambda v: 255 if v > 127 else 0), f["box"]
        save(f["layer"], "man")
        save(a, "cut")
        save(a.point(lambda v: 20 if v else 0), "who")
        # a little more than the figure: hair in the wind, and the shadow at the feet
        r = max(3, round(ih * .018))
        grown = cv2.dilate(np.asarray(a), np.ones((r * 2 + 1, r * 2 + 1), np.uint8))
        feet = Image.new("L", (w, h))
        ImageDraw.Draw(feet).ellipse((x + iw * .02, y + ih * .93, x + iw * .98, min(h - 1, y + ih * 1.05)), fill=255)
        save(Image.fromarray(np.maximum(grown, np.asarray(feet))), "spot")
        q = j["group"][i].get("pose")
        if q:  # read from the picture as it was saved, which can have an empty edge
            bx, by, bw, bh = j["group"][i]["box"]
            put = lambda p: [(x + (p[0] - bx) / bw * iw) / w, (y + (p[1] - by) / bh * ih) / h]
            save(pose.draw({"points": [None if not p else put(p) for p in q]}, w, h), "bones")

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, range(len(G.all))))


def _heads(j, folder, G, w, h):
    """A square for every face that can be seen. -> whose"""
    _, who = G.lay(w, h, j["shot"], True)
    who.convert("RGB").save(_file(j, folder, "all"), compress_level=1)
    px, seen = np.asarray(who), []
    for i, f in enumerate(G.all):
        if not f["face"]:
            continue
        x, y, iw, ih = f["box"]
        k = iw / f["im"].width
        a, b, c, d = x + f["face"][0] * k, y + f["face"][1] * k, x + f["face"][2] * k, y + f["face"][3] * k
        part = (px == f["spot"] * 20)[max(0, round(b)):max(0, round(d)), max(0, round(a)):max(0, round(c))]
        if part.size and part.mean() > .3 and c - a > 12:
            m = Image.new("L", (w, h))
            ImageDraw.Draw(m).rectangle((a, b, c, d), fill=255)
            m.convert("RGB").save(_file(j, folder, f"head{i}"), compress_level=1)
            seen.append(i)
    return seen


def ready(x, rating, to):
    """Everything about one of them that is needed later, read once: their words, their own copy of the picture, the skeleton in it, and where the figure is in it, from 0 to 1."""
    words = person(x["f"], rating)
    with Image.open(store.sticker_path(x["f"])) as im:
        im = group.clean(im)
    im.save(to, compress_level=1)
    x0, y0, x1, y1 = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox() or (0, 0, *im.size)
    return {**words, "pose": pose.inside(im), "box": [x0 / im.width, y0 / im.height, (x1 - x0) / im.width, (y1 - y0) / im.height]}


def everybody(j, folder):
    """Reads them side by side, four at a time."""
    with ThreadPoolExecutor(4) as pool:
        for x, more in zip(j["group"], pool.map(lambda q: ready(q[0], j["rating"], q[1]), list(zip(j["group"], group.who(j, folder))))):
            x.update(more)


def graph(g, j, folder, drafts, detailers, extra):
    """The whole work. extra adds the words of the LoRAs. Returns the graph and the names of its steps."""
    bw, bh = wall.base(j["w"], j["h"])
    G = group.load(j, drafts)
    N = lambda c, **i: {"class_type": c, "inputs": i}
    text = lambda t: N("CLIPTextEncode", text=t, clip=["4", 0])
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    out, steps, template = {k: g[k] for k in ("3", "4", "17")}, {}, g["29"]["inputs"]
    whole, each, negative = words(j)
    put = lambda image, name: N("SaveImage", images=image, filename_prefix=f"{j['id']}/{name}")
    keep = {k: v for k, v in template.items() if k in ("guide_size_for", "steps", "cfg", "sampler_name", "scheduler", "feather", "noise_mask", "force_inpaint", "wildcard", "cycle", "inpaint_model", "noise_mask_feather") and not isinstance(v, list)}
    follow = face.level() != face.OFF and face.ready(j["model"])
    if follow:
        out["201"], out["202"] = N("IPAdapterModelLoader", ipadapter_file=face.MODEL), N("CLIPVisionLoader", clip_name=face.READER)

    out["9"] = N("RescaleCFG", model=["3", 0], multiplier=.4)  # natural colours, see wall.calm

    def after(n, picture, weight):
        """The model that follows a picture."""
        if not follow:
            return ["9", 0]
        out[n + "2"] = N("IPAdapterAdvanced", model=["9", 0], ipadapter=["201", 0], image=picture, clip_vision=["202", 0], weight=weight, weight_type="linear", combine_embeds="concat", start_at=0.0, end_at=1.0, embeds_scaling="V only")
        return [n + "2", 0]

    if j["phase"] == "finish":
        out["71"] = N("LoadImage", image=f"{j['id']}/{j['draft']} [output]")
        image = ["71", 0]
    else:
        out["10"], out["11"] = text(extra(j["full"])), text(j["full_negative"])
        out["12"] = N("EmptyLatentImage", width=bw, height=bh, batch_size=1)
        out["13"] = N("KSampler", model=["3", 0], positive=["10", 0], negative=["11", 0], latent_image=["12", 0], **how, seed=j["seed"], denoise=1.0)
        wall.calm(out, "13")
        out["14"] = N("VAEDecode", samples=["13", 0], vae=["3", 2])
        steps["13"] = ["The empty scene", 0, len(G.all) + 2]
        image = ["14", 0]
        _places(j, folder, G, bw, bh)
        hold = os.path.isfile(os.path.join(store.ENGINE, "models", "controlnet", pose.MODEL))
        if hold:
            out["100"] = N("ControlNetLoader", control_net_name=pose.MODEL)
        for at, i in enumerate(G.order()):
            n, one = f"4{i + 1:02}", lambda what: f"{j['id']}_{what}{i}.png"
            # their figure in the light of the scene: the underdrawing, and also the reference. A reference on white would bring the light of a studio with it
            out[n + "3"], out[n + "4"] = N("LoadImage", image=one("man")), N("LoadImageMask", image=one("cut"), channel="red")
            out[n + "5"] = N("ImageCompositeMasked", destination=image, source=[n + "3", 0], x=0, y=0, resize_source=False, mask=[n + "4", 0])
            out[n + "6"] = N("LoadImage", image=one("who"))
            out[n + "7"] = N("StudioSettle", image=[n + "5", 0], who=[n + "6", 0], light=1.0)
            image = [n + "7", 0]
            out[n + "1"] = N("ImageCrop", image=image, **_square(G.all[i]["box"], bw, bh))
            out[n + "8"] = N("LoadImageMask", image=one("spot"), channel="red")
            out[n + "9"] = N("MaskToSEGS", mask=[n + "8", 0], combined=True, crop_factor=1.35, bbox_fill=False, drop_size=10, contour_fill=False)
            segs = [n + "9", 0]
            if hold and j["group"][i].get("pose"):
                out[n + "a"] = N("LoadImage", image=one("bones"))
                out[n + "b"] = N("ImpactControlNetApplyAdvancedSEGS", segs=segs, control_net=["100", 0], strength=.8, start_percent=0.0, end_percent=.8, control_image=[n + "a", 0], vae=["3", 2])
                segs = [n + "b", 0]
            out[n + "c"], out[n + "d"] = text(extra(each[i])), text(negative)
            out[n] = N("DetailerForEach", **{**keep, "steps": 14, "cfg": how["cfg"], "image": image, "segs": segs, "model": after(n, [n + "1", 0], LIKE), "clip": ["4", 0], "vae": ["3", 2], "guide_size": 1024.0, "guide_size_for": True, "max_size": 1152.0,
                                             "seed": j["seed"] + i + 1, "positive": [n + "c", 0], "negative": [n + "d", 0], "denoise": FREE, "feather": 8, "noise_mask": True, "noise_mask_feather": 12})
            image, steps[n] = [n, 0], [f"Drawing {j['group'][i]['name']}", at + 1, len(G.all) + 2]
        _heads(j, folder, G, bw, bh)
        out["310"], out["500"], out["501"] = N("LoadImage", image=f"{j['id']}_all.png"), text(extra(whole)), text(negative)
        out["311"] = N("StudioSettle", image=image, who=["310", 0], light=.7)
        out["312"] = N("VAEEncode", pixels=["311", 0], vae=["3", 2])
        # the words for the whole picture count everywhere, those of each person where they are: otherwise goggles and tools get lost
        out["315"] = N("ConditioningSetAreaStrength", conditioning=["500", 0], strength=.45)
        both = ["315", 0]
        for i in range(len(G.all)):
            n = f"4{i + 1:02}"
            out[n + "e"] = N("ConditioningSetMask", conditioning=[n + "c", 0], mask=[n + "8", 0], strength=1.0, set_cond_area="default")
            out[n + "f"] = N("ConditioningCombine", conditioning_1=both, conditioning_2=[n + "e", 0])
            both = [n + "f", 0]
        out["313"] = N("KSampler", model=["9", 0], positive=both, negative=["501", 0], latent_image=["312", 0], **{**how, "steps": 12}, seed=j["seed"], denoise=UNITE)
        out["314"] = N("VAEDecode", samples=["313", 0], vae=["3", 2])
        image, steps["313"] = ["314", 0], ["One light for everything", len(G.all) + 1, len(G.all) + 2]
        if j["phase"] == "draft":
            out["70"] = put(image, "draft")
            del out["17"]
            return out, steps
    mw, mh = round(bw * 1.5 / 8) * 8, round(bh * 1.5 / 8) * 8
    seen = _heads(j, folder, G, mw, mh)
    out["500"], out["501"] = text(extra(whole)), text(negative)
    out["18"] = N("ImageUpscaleWithModel", upscale_model=["17", 0], image=image)
    out["19"] = N("ImageScale", image=["18", 0], upscale_method="lanczos", width=mw, height=mh, crop="disabled")
    out["72"] = N("VAEEncode", pixels=["19", 0], vae=["3", 2])
    out["73"] = N("KSampler", model=["3", 0], positive=["500", 0], negative=["501", 0], latent_image=["72", 0], **{**how, "steps": 14}, seed=j["seed"], denoise=AFTER)
    wall.calm(out, "73")
    out["74"] = N("VAEDecode", samples=["73", 0], vae=["3", 2])
    image = ["74", 0]
    row = next((r for r in detailers if r["id"] == "face" and r["on"]), None)
    for i in seen if row else []:
        x, n = j["group"][i], f"6{i + 1:02}"
        got = duo._parts(j, row, x.get("text") or "", bool(x.get("man")))
        if not got:
            continue
        face.portrait(G.all[i]["im"], _file(j, folder, f"face{i}"))
        if follow:
            out[n + "1"] = N("LoadImage", image=f"{j['id']}_face{i}.png")
        out[n + "3"] = N("LoadImageMask", image=f"{j['id']}_head{i}.png", channel="red")
        out[n + "4"] = N("MaskToSEGS", mask=[n + "3", 0], combined=False, crop_factor=1.5, bbox_fill=True, drop_size=10, contour_fill=False)
        out[n + "5"], out[n + "6"] = text(f"{got[0]}, {j['empty']}"), text(got[1])
        out[n] = N("DetailerForEach", **{**keep, "image": image, "segs": [n + "4", 0], "model": after(n, [n + "1", 0], .85), "clip": ["4", 0], "vae": ["3", 2], "guide_size": 768.0, "max_size": 1024.0, "seed": j["seed"], "positive": [n + "5", 0],
                                         "negative": [n + "6", 0], "denoise": .42})
        image, steps[n] = [n, 0], ["Face of " + x["name"], seen.index(i), len(seen)]
    if j["w"] * j["h"] > mw * mh * 1.15:
        out["76"] = N("ImageUpscaleWithModel", upscale_model=["17", 0], image=image)
        image = ["76", 0]
    out["77"] = N("ImageScale", image=image, upscale_method="lanczos", width=j["w"], height=j["h"], crop="disabled")
    out["37"] = put(["77", 0], "wall")
    return out, steps
