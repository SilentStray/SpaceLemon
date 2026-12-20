"""LoRAs: small add-ons for the model. Which ones are used, how strongly, and the words they need."""
import json
import os
import re
import struct
from functools import lru_cache

import store

USES = ("all", "characters", "wallpapers")
ANIM = "animations"  # LoRAs for the video model. They are always used for animations, and only there
# made for other ways of drawing than the ones the app uses: they would only spoil the picture
OTHER = re.compile(r"ip-?adapter|dmd2|hyper-?sd|lightning|turbo|\blcm\b|\d+[ _-]?steps?\b|lightx2v|distill|causvid|accvid|fusionx|self-?forcing|noise_model_rank", re.I)
# the video model has two halves, and a LoRA for it is often two files: how their names say which is which
HALF = (re.compile(r"(?P<half>(?i:high|low))[ _-]?(?i:noise)|(?<![A-Za-z])(?P<word>high|low|High|Low|HIGH|LOW)(?![a-z])|(?<=[a-z0-9])(?P<hump>High|Low)(?![a-z])"),
        re.compile(r"(?<![A-Za-z])(?P<half>HN|LN|hn|ln|H|L)(?![A-Za-z])"))


def folders():
    """The app's own folder, and the one beside each folder with models."""
    beside = [os.path.join(os.path.dirname(d.rstrip("\\/")), "loras") for d in store.settings()["model_folders"]]
    return [os.path.join(store.ENGINE, "models", "loras"), *[d for d in beside if os.path.isdir(d)]]


@lru_cache(maxsize=2000)
def _kind(path, stamp):
    """What it is made for: "sdxl", as Illustrious is, "wan" for the video model, or "". Only the list of parts at the start of the file is read."""
    try:
        with open(path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            if n > 60_000_000:
                return ""
            head = json.loads(f.read(n))
    except (OSError, ValueError, struct.error):
        return ""
    if any(re.search(r"blocks[._]\d+[._]cross_attn", k) for k in head):
        deep = {v["shape"][-1] for k, v in head.items() if "cross_attn" in k and re.search(r"lora_A|lora_down|\.down\.", k) and v.get("shape")}
        return "wan" if not deep or 5120 in deep else ""  # the 14B model; the small ones are 3072 and 1536
    made = str((head.pop("__metadata__", None) or {}).get("ss_base_model_version") or "")
    if not any(k.startswith(("lora_unet", "unet.", "lora_te")) for k in head):
        return ""
    wide = {v["shape"][-1] for k, v in head.items() if "attn2" in k and "to_k" in k and len(v.get("shape") or []) >= 2}
    if 2048 in wide:
        return "sdxl"
    return "sdxl" if not wide & {768, 1024} and (made.startswith("sdxl") or any("te2_" in k for k in head)) else ""


def files(kind="sdxl"):
    """{name as the engine knows it: full path}"""
    out = {}
    for d in folders():
        for r, _, fs in os.walk(d):
            for f in fs:
                p = os.path.join(r, f)
                if f.lower().endswith(".safetensors") and not OTHER.search(f) and _kind(p, os.path.getmtime(p)) == kind:
                    out.setdefault(os.path.relpath(p, d), p)
    return out


def half(name):
    """("high", "low" or "", the name without that word, is it certain)"""
    stem = os.path.splitext(os.path.basename(name))[0]
    for sure, p in ((True, HALF[0]), (False, HALF[1])):
        m = p.search(stem)
        if m:
            rest = re.sub(r"[ _-]{2,}", " ", stem[:m.start()] + " " + stem[m.end():]).strip(" _-")
            return ("high" if next(x for x in m.groups() if x)[0] in "hH" else "low"), rest, sure
    return "", stem, True


def pairs():
    """The LoRAs for the video model: {file: {name, high, low}}. Two files that belong together are one."""
    groups = {}
    for f in sorted(files("wan")):
        h, rest, sure = half(f)
        key = os.path.dirname(f).lower(), re.sub(r"^\d+|[^a-z0-9]", "", rest.lower()) if h else f
        groups.setdefault(key, []).append((h, rest, sure, f))
    out = {}
    for g in groups.values():
        high, low = [x for x in g if x[0] == "high"], [x for x in g if x[0] == "low"]
        if len(high) == len(low) == 1:
            out[high[0][3]] = {"name": high[0][1] or low[0][1] or "LoRA", "high": high[0][3], "low": low[0][3]}
            continue
        for h, _, sure, f in g:  # one file: for both halves, unless its name clearly says which one
            out[f] = {"name": os.path.splitext(os.path.basename(f))[0], "high": f if h != "low" or not sure else "", "low": f if h != "high" or not sure else ""}
    return out


def _known_words(path):
    """The trigger words, when the file was downloaded together with its description."""
    try:
        got = (store.read_json(path[:-12] + ".metadata.json", {}).get("civitai") or {}).get("trainedWords") or []
        return ", ".join(str(x).strip(" ,") for x in got if str(x).strip(" ,"))[:300]
    except AttributeError:
        return ""


def load():
    """Every LoRA that fits one of the models: [{file, name, on, strength, use, words, missing, note}]. The ones in use come first."""
    have, mine, out, paths = files(), {x["file"]: x for x in store.settings().get("loras") or []}, [], files("wan")
    video = pairs()
    for f in video:
        x = mine.pop(f, None) or {"file": f, "on": False, "strength": .8, "words": _known_words(paths[f])}
        v = video[f]
        note = "" if v["high"] and v["low"] and v["high"] != v["low"] else "One file, used for the whole movement." if v["high"] and v["low"] else \
            f"Only the {'high' if v['high'] else 'low'} noise file is here. Put the {'low' if v['high'] else 'high'} noise file beside it for the full effect."
        out.append({**x, "use": ANIM, "name": v["name"], "missing": False, "note": note})
    for f in {**dict.fromkeys(mine), **dict.fromkeys(have)}:
        x = mine.get(f) or {"file": f, "on": False, "strength": .8, "use": "all", "words": _known_words(have[f])}
        if f in have or x["on"]:
            out.append({**x, "name": os.path.splitext(os.path.basename(f))[0], "missing": f not in have, "note": ""})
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
        out.append({"file": was["file"], "on": bool(r.get("on")), "strength": round(k, 2), "use": ANIM if was["use"] == ANIM else r.get("use") if r.get("use") in USES else "all", "words": words})
    keep = {x["file"]: x for x in store.settings().get("loras") or []}
    keep.update({x["file"]: x for x in out})
    if sum(x["on"] and x["use"] == ANIM for x in keep.values()) > 3:
        raise store.Problem("Use at most 3 LoRAs for animations at the same time. They take a lot of memory.")
    if sum(x["on"] and x["use"] != ANIM for x in keep.values()) > 8:
        raise store.Problem("Use at most 8 LoRAs at the same time. More than 3 or 4 usually spoil the picture.")
    store.save_settings(loras=list(keep.values()))
    return load()


def chosen(kind):
    """What a new picture uses: [{file, strength, words}]"""
    use = ANIM if kind == "anim" else "wallpapers" if kind == "wall" else "characters"
    rows = [x for x in store.settings().get("loras") or [] if x["on"] and x["strength"] and x["use"] in ((use,) if use == ANIM else ("all", use))]
    return [{k: x[k] for k in ("file", "strength", "words")} for x in rows]


def words(j, text):
    """The prompt with the words of the LoRAs in front."""
    new = [x["words"] for x in j.get("loras") or [] if x["words"]]
    return ", ".join([*new, text]) if new else text


def put_video(g, j):
    """The same for an animation: each half of the video model gets its own file."""
    rows = j.get("loras") or []
    if not rows:
        return g
    have = pairs()
    for half_, node in (("high", "1"), ("low", "2")):
        model = [node, 0]
        users = [(x, k) for x in g.values() for k, v in x["inputs"].items() if v == [node, 0]]
        for i, x in enumerate(rows):
            if x["file"] not in have:
                raise store.Problem(f"The LoRA {os.path.basename(x['file'])} was not found. Switch it off in Advanced, or put the file back.")
            if have[x["file"]][half_]:
                n = f"3{node}{i}"
                g[n] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": have[x["file"]][half_], "strength_model": x["strength"]}}
                model = [n, 0]
        for x, k in users:
            x["inputs"][k] = model
    return g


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
