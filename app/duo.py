"""Two characters in one scene. Each has their own words, face and details, and keeps to one half of the page: that way their looks don't mix."""
import os
import re

from PIL import Image, ImageFilter

import detail
import face
import mix
import pick
import store
import style
import wall
import wardrobe
import wear

PAGE = {"": (1216, 896), "landscape": (1344, 896), "portrait": (896, 1344), "film": (1344, 768)}
DO = (("Side by side", "standing side by side, smile, looking at viewer"), ("Best friends", "friends, arm around another's shoulder, smile, looking at viewer"), ("High five", "high five, smile, looking at another"),
      ("Back to back", "back-to-back, crossed arms, confident, looking at viewer"), ("Rivals", "rivalry, facing another, glaring, clenched hands, looking at another"), ("Holding hands", "holding hands, smile, looking at another"),
      ("Hug", "hug, happy, smile"), ("Couple", "couple, standing close together, holding hands, blush, smile, looking at another"), ("Dancing", "dancing, holding hands, smile, looking at another"),
      ("Having a drink", "sitting, table, holding cup, smile, looking at another"), ("Walking together", "walking, side by side, talking, smile"), ("Taking a selfie", "selfie, v, smile, looking at viewer"))
AGAINST = "(solo, 1other, 3girls, 3boys, crowd, extra people, split screen, border, multiple views:1.2)"
HERS, HIS = "(beard, stubble, facial hair, mustache, masculine face, muscular:1.3)", "(breasts, cleavage, makeup, lipstick, long eyelashes, feminine face:1.3)"  # what the other one has, for each half
CLOTHES = .55  # how strongly the picture of the clothes is followed: a little less than for one character, so the pose stays free
COUNT = re.compile(r"^(?:solo|1girl|1boy|[2-6]\+?girls|[2-6]\+?boys|multiple (?:girls|boys|views))$", re.I)


def person(prompt, theme, rating, mild, name, outfit=None, sure=False):
    """What is known about one of them, without a pose: look, clothes and whatever is special. outfit: the clothes, when they are decided already; sure: those in the prompt are"""
    c, him = pick.cut(prompt, theme, rating), store.man(prompt)
    worn = outfit or (wardrobe.tags(wardrobe.invent(theme, him, name)) if mild else c["clothes"])
    look = [x for x in c["look"] if mix.bare(x).lower() not in pick.WHO]
    return {"man": him, "text": ", ".join(x for x in (", ".join(look), f"({', '.join(mix.bare(x) for x in worn)}:{1.2 if outfit or sure else 1.1})" if worn else "", ", ".join(c["special"])) if x)}


def second(r, rating):
    """The other one, from a picture in Characters. r: f, act (what they do together, in words)"""
    if not r or not r.get("f"):
        return None
    x = next((x for x in store.library() if x["f"] == r["f"]), None)
    if not x:
        raise store.Problem("The picture of the second character is not in Characters any more. Choose another one.")
    p = store.prompt_of(x["f"])
    if not p.get("prompt"):
        raise store.Problem("The prompt of the second character's picture is not known. Choose another picture.")
    who = person(p["prompt"], x["theme"], x["rating"], not wear.may(x["rating"], rating), x["name"], r.get("worn"))
    return {"f": x["f"], "name": x["name"], "act": ", ".join(pick.words(r.get("act"))) or DO[0][1], "fixed": bool(r.get("worn")), **who}


def words(prompt, theme, rating, other, scene, light, shot, negative):
    """(prompt of the first, prompt of the second, negative)"""
    one = person(prompt, theme, rating, False, "", None, other.get("fixed"))
    men = one["man"] + other["man"]
    who = ("(2girls, multiple girls:1.2), adult women, (mature female:1.2)", "1girl, 1boy, adults", "(2boys, multiple boys:1.2), adult men, (mature male:1.2)")[men]
    back = ", ".join(x for x in (scene, wall.LIGHTS.get(light, ""), "scenery, detailed background, beautiful lighting") if x)
    out = []
    for x in (one, other):
        mine = ("(1boy, adult man, masculine:1.2), " if x["man"] else "(1girl, adult woman, feminine face:1.2), ") if men == 1 else ""
        out.append(store.booru(f"{who}, {other['act']}, {wall.SHOTS[shot if shot in wall.SHOTS else 'full']}, {mine}{x['text']}, {back}, masterpiece, best quality, amazing quality"))
    if store.YOUNG.search(" ".join(out)):
        raise store.Problem("The prompt has a word for a child or teenager. These characters are adults only, so take it out.")
    negative = wall.drop(store.booru(negative), COUNT, wall.SCENERY)
    return out[0], out[1], ", ".join(x for x in (AGAINST, "(2boys, 2girls, multiple boys, multiple girls:1.2)" if men == 1 else "", store.AGE_NEGATIVE, negative, wall.AVOID.replace("2girls, multiple girls, ", "")) if x)


def file(j, what, folder):
    return os.path.join(folder, f"{j['id']}_{what}.png")


def prepare(j, folder):
    """The two halves of the page, and the face of the second one."""
    W, H = PAGE.get(j.get("shape"), PAGE[""])
    os.makedirs(folder, exist_ok=True)
    for what, box in (("half1", (0, 0, W // 2, H)), ("half2", (W // 2, 0, W, H))):
        with Image.new("L", (W, H), 0) as m:
            m.paste(255, box)
            m.filter(ImageFilter.GaussianBlur(24)).convert("RGB").save(file(j, what, folder))
    src = face.source(j["duo"]["name"], "" if j.get("style") else j["duo"]["f"])
    if j.get("face", face.OFF) != face.OFF and src:
        face.picture(src, file(j, "face2", folder))


def _parts(j, r, prompt, him):
    """(prompt, negative) of one detailer for one of the two."""
    if r["built_in"] and him:
        return detail.for_him(r["id"], prompt, r["prompt"], r["avoid"])
    tags = [mix.bare(x) for x in mix.tags(store.booru(prompt))]
    if r["built_in"]:
        mine = ", ".join(x for x in tags if re.search(detail.HIS_PART[r["id"]], x, re.I))
        text = f"{r['prompt']}, {mine}" if mine else r["prompt"]
    else:
        text = ", ".join(x for x in ("adult man" if him else "", r["prompt"], ", ".join(tags) if r["own"] else "") if x)
    return store.final_prompt(text, "{sticker}, masterpiece, best quality, amazing quality" if him else "1girl, solo, adult woman, (mature female:1.1), {sticker}, masterpiece, best quality, amazing quality",
                              r["avoid"] + ", text, watermark, blurry, worst quality, low quality")


def graph(g, j, folder, extra, detailers):
    """The whole work for a scene with two. extra adds the words of the LoRAs. Returns the graph and the names of its steps."""
    d, S = j["duo"], j.get("style")
    W, H = PAGE.get(j.get("shape"), PAGE[""])
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    out, steps, template = {k: g[k] for k in ("3", "4", "10", "11", "17")}, {}, g["29"]["inputs"]
    text = lambda t: {"class_type": "CLIPTextEncode", "inputs": {"text": t, "clip": ["4", 0]}}
    out["10"], out["11"] = text(j["full"]), text(j["full_negative"])
    have = [w for w in ("face", "face2") if os.path.isfile(file(j, w, folder))] if face.level(j.get("face")) != face.OFF and face.ready(j["model"]) else []
    drawing, close, change = [(x * style.ease(S) if i < 2 else x) for i, x in enumerate(face.LEVELS.get(j.get("face"), face.LEVELS["normal"]))]
    if have:
        out["201"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face.MODEL}}
        out["202"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": face.READER}}
        for w in have:
            out["21" + str(len(w) - 4)] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}_{w}.png"}}

    def follow(n, w, model, weight, mask=None):
        if w not in have:
            return model
        out[n] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": model, "ipadapter": ["201", 0], "image": ["21" + str(len(w) - 4), 0], "clip_vision": ["202", 0], "weight": weight, "weight_type": "linear",
                                                                "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only", **({"attn_mask": mask} if mask else {})}}
        return [n, 0]
    if j["phase"] == "finish":
        out["71"] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}/{j['draft']} [output]"}}
        image = ["71", 0]
    else:
        out["12"] = text(extra(style.put(S, d["full"], "")[0]))
        for n, k in (("620", 1), ("630", 2)):
            out[n] = {"class_type": "LoadImageMask", "inputs": {"image": f"{j['id']}_half{k}.png", "channel": "red"}}
            out[n[:2] + "1"] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": ["10" if k == 1 else "12", 0], "mask": [n, 0], "strength": 1.0, "set_cond_area": "default"}}
        out["640"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": ["621", 0], "conditioning_2": ["631", 0]}}
        negative = ["11", 0]
        if d["man"] != store.man(j["prompt"]):  # otherwise she gets his beard
            for n, k, t in (("651", 1, HIS if d["man"] is False else HERS), ("654", 2, HIS if d["man"] else HERS)):
                out[n] = text(t + ", " + j["full_negative"])
                out[str(int(n) + 1)] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": [n, 0], "mask": ["620" if k == 1 else "630", 0], "strength": 1.0, "set_cond_area": "default"}}
            out["657"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": ["652", 0], "conditioning_2": ["655", 0]}}
            negative = ["657", 0]
        model = follow("204", "face2", follow("203", "face", ["3", 0], drawing * .85, ["620", 0]), drawing * .85, ["630", 0])
        for n, k in (("221", False), ("223", True)):  # the clothes, each on their own half
            if face.ready(j["model"]) and os.path.isfile(wear.file(j, folder, k)):
                out.setdefault("201", {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face.MODEL}})
                out.setdefault("202", {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": face.READER}})
                out[n[:2] + str(int(n[2]) - 1)] = {"class_type": "LoadImage", "inputs": {"image": os.path.basename(wear.file(j, folder, k))}}
                out[n] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": model, "ipadapter": ["201", 0], "image": [n[:2] + str(int(n[2]) - 1), 0], "clip_vision": ["202", 0], "weight": CLOTHES * style.ease(S), "weight_type": "linear",
                                                                        "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only", "attn_mask": ["630" if k else "620", 0]}}
                model = [n, 0]
        if j["mode"] == "redraw":
            out["60"] = {"class_type": "LoadImage", "inputs": {"image": j["id"] + ".png"}}
            out["61"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["60", 0], "vae": ["3", 2]}}
        else:
            out["61"] = {"class_type": "EmptyLatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}}
        out["13"] = {"class_type": "KSampler", "inputs": {"model": model, "positive": ["640", 0], "negative": negative, "latent_image": ["61", 0], **how, "seed": j["seed"], "denoise": j["amount"] if j["mode"] == "redraw" else 1.0}}
        wall.calm(out, "13")
        out["14"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}}
        image = ["14", 0]
        if j["phase"] == "draft":
            out["70"] = {"class_type": "SaveImage", "inputs": {"images": image, "filename_prefix": j["id"] + "/draft"}}
            out.pop("17")
            return out, {}
    out["18"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["17", 0], "image": image}}
    out["19"] = {"class_type": "ImageScaleBy", "inputs": {"upscale_method": "lanczos", "scale_by": .5, "image": ["18", 0]}}
    image, rows, files = ["19", 0], [r for r in style.details(S, detailers) if r["on"]], detail.files()
    keep = {k: v for k, v in template.items() if k in ("guide_size_for", "steps", "cfg", "sampler_name", "scheduler", "feather", "noise_mask", "force_inpaint", "wildcard", "cycle", "inpaint_model", "noise_mask_feather") and not isinstance(v, list)}
    models = [follow("206", "face", ["3", 0], close), follow("207", "face2", ["3", 0], close)]
    if "206" not in out:
        models[0] = ["3", 0]
    for i, r in enumerate(rows):
        if r["model"] not in files:
            raise store.Problem(f"The detector file {r['model'].split('/')[-1]} of the detailer {r['name']} is missing. Put it back, or switch the detailer off.")
        q = f"9{i:02}"
        out[q + "0"] = {"class_type": "UltralyticsDetectorProvider", "inputs": {"model_name": r["model"]}}
        out[q + "1"] = {"class_type": "BboxDetectorSEGS", "inputs": {"bbox_detector": [q + "0", 0], "image": image, "threshold": r["confidence"], "dilation": 10, "crop_factor": r["room"], "drop_size": 10, "labels": "all"}}
        # what starts in the left part belongs to the first one, the rest to the second
        out[q + "2"] = {"class_type": "ImpactSEGSRangeFilter", "inputs": {"segs": [q + "1", 0], "target": "x1", "mode": True, "min_value": 0, "max_value": round(W * 2 * .46)}}
        for k, (prompt, him) in enumerate(((j["prompt"], store.man(j["prompt"])), (d["text"], d["man"]))):
            if him and not r["built_in"] and detail.HERS.search(r["name"] + ", " + r["prompt"]):
                continue
            got = _parts(j, r, prompt, him)
            if not got:
                continue
            if not him and d["man"] != store.man(j["prompt"]):
                got = got[0], HERS + ", " + got[1]
            n = f"{q}{5 + k}"
            out[n + "1"], out[n + "2"] = text(got[0]), text(got[1])
            out[n] = {"class_type": "DetailerForEach", "inputs": {**keep, "image": image, "segs": [q + "2", k], "model": models[k] if r["id"] in ("face", "eyes") else ["3", 0], "clip": ["4", 0], "vae": ["3", 2], "guide_size": float(r["size"]),
                      "max_size": float(max(r["size"], template["max_size"])), "seed": j["seed"], "positive": [n + "1", 0], "negative": [n + "2", 0], "denoise": max(r["amount"], change) if r["id"] == "face" and f"20{6 + k}" in out else r["amount"]}}
            image, steps[n] = [n, 0], [r["name"], i, len(rows)]
    out["37"] = {"class_type": "SaveImage", "inputs": {"images": image, "filename_prefix": f"{j['id']}/{j['stem']}"}}
    return out, steps
