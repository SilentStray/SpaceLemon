"""LoRAs: small add-ons for the model. Which ones are used, how strongly, and the words they need."""
import json
import os
import re
import struct
from functools import lru_cache

import store

USES = ("all", "characters", "wallpapers")
# made for other ways of drawing than the ones the app uses: they would only spoil the picture
OTHER = re.compile(r"ip-?adapter|dmd2|hyper-?sd|lightning|turbo|\blcm\b|\d+[ _-]?steps?\b", re.I)


def folders():
    """The app's own folder, and the one beside each folder with models."""
    beside = [os.path.join(os.path.dirname(d.rstrip("\\/")), "loras") for d in store.settings()["model_folders"]]
    return [os.path.join(store.ENGINE, "models", "loras"), *[d for d in beside if os.path.isdir(d)]]


@lru_cache(maxsize=2000)
def _fits(path, stamp):
    """Made for SDXL, as Illustrious is. Only the list of parts at the start of the file is read."""
    try:
        with open(path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            if n > 60_000_000:
                return False
            head = json.loads(f.read(n))
    except (OSError, ValueError, struct.error):
        return False
    made = str((head.pop("__metadata__", None) or {}).get("ss_base_model_version") or "")
    if not any(k.startswith(("lora_unet", "unet.", "lora_te")) for k in head):
        return False
    wide = {v["shape"][-1] for k, v in head.items() if "attn2" in k and "to_k" in k and len(v.get("shape") or []) >= 2}
    if 2048 in wide:
        return True
    return not wide & {768, 1024} and (made.startswith("sdxl") or any("te2_" in k for k in head))


def files():
    """{name as the engine knows it: full path}"""
    out = {}
    for d in folders():
        for r, _, fs in os.walk(d):
            for f in fs:
                p = os.path.join(r, f)
                if f.lower().endswith(".safetensors") and not OTHER.search(f) and _fits(p, os.path.getmtime(p)):
                    out.setdefault(os.path.relpath(p, d), p)
    return out


def _known_words(path):
    """The trigger words, when the file was downloaded together with its description."""
    try:
        got = (store.read_json(path[:-12] + ".metadata.json", {}).get("civitai") or {}).get("trainedWords") or []
        return ", ".join(str(x).strip(" ,") for x in got if str(x).strip(" ,"))[:300]
    except AttributeError:
        return ""


def load():
    """Every LoRA that fits the model: [{file, name, on, strength, use, words, missing}]. The ones in use come first."""
    have, mine, out = files(), {x["file"]: x for x in store.settings().get("loras") or []}, []
    for f in {**dict.fromkeys(mine), **dict.fromkeys(have)}:
        x = mine.get(f) or {"file": f, "on": False, "strength": .8, "use": "all", "words": _known_words(have[f])}
        if f in have or x["on"]:
            out.append({**x, "name": os.path.splitext(os.path.basename(f))[0], "missing": f not in have})
    return sorted(out, key=lambda x: (not x["on"], x["name"].lower()))


def save(rows):
    have, out = {x["file"]: x for x in load()}, []
    for r in rows:
        was = have.get(r.get("file"))
        if not was:
            raise store.Problem("That LoRA was not found. Press the refresh button.")
        try:
            k = float(r.get("strength"))
        except (TypeError, ValueError):
            k = 99
        if not -2 <= k <= 2:
            raise store.Problem(f"The strength of {was['name']}: give a number from -2 to 2. Normal is 0.6 to 1.")
        words = " ".join(str(r.get("words") or "").split())[:500].strip(" ,")
        if words:
            store.final_prompt(words, "", "")  # the same rules as for every prompt
        out.append({"file": was["file"], "on": bool(r.get("on")), "strength": round(k, 2), "use": r.get("use") if r.get("use") in USES else "all", "words": words})
    keep = {x["file"]: x for x in store.settings().get("loras") or []}
    keep.update({x["file"]: x for x in out})
    if sum(x["on"] for x in keep.values()) > 8:
        raise store.Problem("Use at most 8 LoRAs at the same time. More than 3 or 4 usually spoil the picture.")
    store.save_settings(loras=list(keep.values()))
    return load()


def chosen(kind):
    """What a new picture uses: [{file, strength, words}]"""
    use = "wallpapers" if kind == "wall" else "characters"
    rows = [x for x in store.settings().get("loras") or [] if x["on"] and x["strength"] and x["use"] in ("all", use)]
    return [{k: x[k] for k in ("file", "strength", "words")} for x in rows]


def words(j, text):
    """The prompt with the words of the LoRAs in front."""
    new = [x["words"] for x in j.get("loras") or [] if x["words"]]
    return ", ".join([*new, text]) if new else text


def put(g, j):
    """Places the LoRAs between the model and everything that uses it."""
    rows = j.get("loras") or []
    if not rows or "3" not in g:
        return g
    have, model, clip, new = files(), ["3", 0], ["3", 1], {}
    for i, x in enumerate(rows):
        if x["file"] not in have:
            raise store.Problem(f"The LoRA {os.path.basename(x['file'])} was not found. Switch it off in Advanced, or put the file back.")
        n = f"30{i}"
        new[n] = {"class_type": "LoraLoader", "inputs": {"model": model, "clip": clip, "lora_name": x["file"], "strength_model": x["strength"], "strength_clip": x["strength"]}}
        model, clip = [n, 0], [n, 1]
    for node in g.values():
        for k, v in node["inputs"].items():
            if v == ["3", 0]:
                node["inputs"][k] = model
            elif v == ["3", 1]:
                node["inputs"][k] = clip
    g.update(new)
    return g
