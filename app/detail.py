"""The detailers: each one finds a part of the picture with a detection model and redraws it as a close-up.
They run from top to bottom when a sticker is finished. The list is kept in data/detailers.json."""
import copy
import os
import re
import uuid

import edit
import store

FOLDER = os.path.join(store.ENGINE, "models", "ultralytics")
FILE = os.path.join(store.DATA, "detailers.json")
# built in: (detector node, prompt node, detailer node) in graph.json
NODES = {"face": ("24", "49", "25"), "eyes": ("26", "50", "27"), "hands": ("28", "55", "29")}
LIMITS = {"amount": (.05, 1.0), "confidence": (.05, .95), "room": (1.0, 8.0), "size": (256, 1280)}


def built_in(graph):
    out = []
    for k, (_, p, d) in NODES.items():
        a, b = graph[p]["inputs"], graph[d]["inputs"]
        out.append({"id": k, "name": k.capitalize(), "built_in": True, "on": True, "model": {"face": "bbox/face_yolov8m.pt", "eyes": "bbox/Eyes.pt", "hands": "bbox/hand_yolov8s.pt"}[k],
                    "prompt": a["always_add"], "avoid": a["negative"], "own": True, "amount": b["denoise"], "confidence": a["confidence"],
                    "room": b["bbox_crop_factor"], "size": int(b["guide_size"])})
    return out


def files():
    out = []
    for kind in ("bbox", "segm"):
        d = os.path.join(FOLDER, kind)
        for r, _, fs in os.walk(d):
            out += [kind + "/" + os.path.relpath(os.path.join(r, f), d).replace(os.sep, "/") for f in fs if f.lower().endswith(".pt")]
    return sorted(out, key=str.lower)


def load(graph):
    saved, base = store.read_json(FILE, None), built_in(graph)
    if not isinstance(saved, list):
        return base
    return saved + [b for b in base if not any(x["id"] == b["id"] for x in saved)]


def save(rows, graph):
    """Checks the whole list before anything is written."""
    if not isinstance(rows, list) or len(rows) > 20:
        raise store.Problem("There can be at most 20 detailers.")
    base, have, out = {b["id"]: b for b in built_in(graph)}, files(), []
    for r in rows:
        b = base.get(r.get("id"))
        x = {"id": b["id"] if b else r.get("id") if re.fullmatch(r"[0-9a-f]{12}", str(r.get("id"))) else uuid.uuid4().hex[:12],
             "name": b["name"] if b else " ".join(str(r.get("name") or "").split())[:40], "built_in": bool(b), "on": bool(r.get("on", True)),
             "model": b["model"] if b else str(r.get("model") or ""), "own": True if b else bool(r.get("own")),
             "prompt": str(r.get("prompt") or "").strip()[:4000], "avoid": str(r.get("avoid") or "").strip()[:4000]}
        if not x["name"]:
            raise store.Problem("Give the detailer a name.")
        if any(o["id"] == x["id"] or o["name"].lower() == x["name"].lower() for o in out):
            raise store.Problem(f"There is already a detailer called {x['name']}.")
        if not b and x["model"] not in have and x["on"]:
            raise store.Problem(f"Choose a detector file for {x['name']}.")
        if not b and not x["prompt"] and not x["own"]:
            raise store.Problem(f"Write a prompt for {x['name']}, or let it use the character's own prompt.")
        if store.YOUNG.search(store.booru(x["prompt"])):
            raise store.Problem("The prompt has a word for a child or teenager. These characters are adults only, so take it out.")
        for k, (lo, hi) in LIMITS.items():
            try:
                x[k] = min(hi, max(lo, float(r.get(k))))
            except (TypeError, ValueError):
                raise store.Problem(f"Check the numbers of {x['name']}.") from None
        x["size"] = round(x["size"] / 8) * 8
        out.append(x)
    store.write_json(FILE, out)
    return load(graph)


def new_file(name):
    """Where an added detector goes. Nothing is ever overwritten."""
    name = re.sub(r"[^\w .+()-]+", "_", os.path.basename(str(name).replace("\\", "/"))).strip(" .")
    if not name.lower().endswith(".pt"):
        raise store.Problem("Choose a detection model that ends in .pt (a YOLO model).")
    p = os.path.join(FOLDER, "bbox", name)
    if os.path.exists(p) or os.path.exists(os.path.join(FOLDER, "segm", name)):
        raise store.Problem(f"There is already a detector called {name}.")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


STYLE_NEGATIVE = re.compile(
    r"\b(bad quality|worst quality|worst detail|sketch|worst aesthetic|normal quality|average quality|"
    r"oldest|old|early|very displeasing|displeasing|adversarial noise|artistic error|unfinished|"
    r"flat color|monochrome|jpeg artifacts|compression artifacts)\b",
    re.I,
)


def _style_negative(full_negative):
    """Keeps quality/aesthetic negative tags from the sticker so detailers match the body's rendering style."""
    if not full_negative:
        return ""
    kept = []
    for raw in store.booru(full_negative).split(","):
        tag = raw.strip()
        if tag and STYLE_NEGATIVE.search(tag):
            kept.append(tag)
    return ", ".join(dict.fromkeys(kept))


# ---- men: the prompts that come with the engine's detailers are written for women
SKIN = r"\b(?:skin|tan|scales|freckles|robot joints)$"
EYES = r"\beyes$|^heterochromia$|^one eye closed$"
HIS_PART = {
    "face": EYES + "|" + SKIN + r"|\b(?:hair|bangs|sidelocks|ponytail|bun|braids?|undercut|sidecut|dreadlocks|cornrows|mohawk|afro|pompadour|bald|buzz cut|crew cut|hair slicked back)$|beard|stubble|goatee|mustache|sideburns|eyebrows?$|"
            r"\bjaw|wrinkle|smile|grin|smirk|blush|mouth|\blips?\b|teeth|fangs|tusks|^(?:happy|sad|angry|determined|serious|laughing|surprised|confident|expressionless|smug|curious|evil|nervous|singing|looking back)$|"
            r"scars? (?:on|across) (?:cheek|nose|face|eye)|^facial mark|^nose piercing$|glasses$|eyewear$|monocle|eyepatch|"
            r"\b(?:hat|cap|crown|helmet|hood|headband|mask|headphones|bandana|headscarf|beret|turban|circlet|headdress|ears|horns|antlers|halo)$|\bon head$",
    "eyes": EYES + "|" + SKIN + r"|smile|grin|eyebrows?$|^(?:happy|determined|serious|angry)$|glasses$|eyewear$|eyepatch|scars? across eye|^hair over one eye$",
    "hands": SKIN + r"|^(?:holding|adjusting|playing|pointing|waving|throwing|writing|carrying|reaching)\b|\bhands?\b|gloves$|gauntlets$|hand wraps|^(?:crossed arms|salute|thumbs up|v|claws|arms up)$"}
HIS_WORDS = {"face": "male focus, (masculine face:1.2), handsome, defined jawline", "eyes": "male focus, masculine eyes", "hands": "male focus, male hands"}
HIS_AVOID = {"face": "(1girl, female, feminine face, androgynous:1.2), long eyelashes, makeup, lipstick, eyeshadow", "eyes": "(1girl, female, feminine, androgynous:1.2), long eyelashes, makeup, eyeshadow, eyeliner", "hands": "1girl, female, nail polish, long fingernails"}
HERS = re.compile(r"\b(?:breasts?|boobs?|areolae?|pussy|vagina|vulva|labia|clitor\w*)\b", re.I)


def for_him(part, prompt, add, avoid):
    """(prompt, negative) for a man's face, eyes or hands, or None when they can't be seen in this pose."""
    tags = [t for t in (re.sub(r":[\d.]+$", "", x.strip().strip("()")) for x in store.booru(prompt).split(",")) if t]
    if part != "hands" and "from behind" in tags and "looking back" not in tags or part == "eyes" and "closed eyes" in tags:
        return None
    mine = [t for t in dict.fromkeys(tags) if re.search(HIS_PART[part], t, re.I)]
    add = re.sub(r"\bbeautiful (?=face|eyes)", "handsome " if part == "face" else "sharp ", add)
    text = ", ".join(x for x in ("adult man", HIS_WORDS[part], ", ".join(mine), add) if x)
    return store.final_prompt(text, "1girl, solo, adult woman, (mature female:1.1), {sticker}, masterpiece, best quality, amazing quality",
                              ", ".join(x for x in (HIS_AVOID[part], avoid, "text, watermark, blurry, worst quality, low quality, lowres") if x))


def apply(g, j, rows):
    """Puts the detailers of this sticker into the engine's work, in order. Returns {node: [name, number, of how many]}."""
    his = store.man(j["prompt"])
    rows = [r for r in rows if r["on"] and not (his and not r["built_in"] and HERS.search(r["name"] + ", " + r["prompt"]))]
    have, image, steps, template = files(), g["25"]["inputs"]["image"], {}, copy.deepcopy(g["29"])
    complexion = {k: j.get(k) for k in ("skin_tone", "undertone")}
    skin_tags = store.appearance_prompt("", "", "", complexion)[0]
    style_neg = _style_negative(j.get("full_negative") or j.get("negative") or "")
    for i, r in enumerate(rows):
        if r["model"] not in have:
            raise store.Problem(f"The detector file {r['model'].split('/')[-1]} of the detailer {r['name']} is missing. Put it back, or switch the detailer off.")
        if r["built_in"]:
            _, p, n = NODES[r["id"]]
            add = ", ".join(x for x in (r["prompt"], skin_tags) if x)
            avoid = ", ".join(x for x in (r["avoid"], style_neg) if x)
            g[p]["inputs"].update(always_add=add, negative=avoid, confidence=r["confidence"])
            if his:
                full, neg = for_him(r["id"], g[p]["inputs"]["prompt"], add, avoid) or ("", "")
                g[p] = {"class_type": "CLIPTextEncode", "inputs": {"text": full, "clip": ["4", 0]}}
                g[p + "1"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 0]}}
                g[n]["inputs"].update(positive=[p, 0], negative=[p + "1", 0], bbox_threshold=r["confidence"] if full else 1.0)  # 1.0: nothing is found, the picture stays as it is
        else:
            n, q = f"9{i:02}0", f"9{i:02}"
            text = ", ".join(x for x in ("adult man" if store.man(j["prompt"]) else "", r["prompt"], j["prompt"] if r["own"] else "") if x)
            avoid = ", ".join(x for x in (r["avoid"], style_neg) if x)
            full, neg = store.final_prompt(text, edit.COMMON, avoid, complexion if r["own"] else None)
            g[q + "1"] = {"class_type": "UltralyticsDetectorProvider", "inputs": {"model_name": r["model"]}}
            g[q + "2"] = {"class_type": "CLIPTextEncode", "inputs": {"text": full, "clip": ["4", 0]}}
            g[q + "3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 0]}}
            g[n] = copy.deepcopy(template)
            g[n]["inputs"].update(positive=[q + "2", 0], negative=[q + "3", 0], bbox_detector=[q + "1", 0], bbox_threshold=r["confidence"], seed=j["seed"])
        g[n]["inputs"].update(image=image, denoise=r["amount"], bbox_crop_factor=r["room"], guide_size=float(r["size"]),
                              max_size=float(max(r["size"], g[n]["inputs"]["max_size"])))
        image, steps[n] = [n, 0], [r["name"], i, len(rows)]
    for k, nodes in NODES.items():
        if not any(r["id"] == k for r in rows):
            for n in (*nodes, nodes[1] + "1"):
                g.pop(n, None)
    g["15"]["inputs"]["image"] = image
    return steps
