"""Reads booru tags from a picture, for the reference in Create and Scene. The model is an optional download; a picture this app made has its own words."""
import csv
import os
import re
import threading

import numpy as np
from PIL import Image

import mix
import pick
import rules
import store
import wall
import wear

FILES = [os.path.join(store.ENGINE, "models", "tagger", x) for x in ("wd-swinv2-tagger-v3.onnx", "wd-swinv2-tagger-v3.csv")]
SURE = .35  # how sure the reader has to be; for the rest, which is often about the drawing and not the character, a little more
MANY = {"actions": (.35, 3), "special": (.55, 8), "intimate": (.55, 8), "pose": (.35, 8), "clothes": (.35, 16), "look": (.35, 16)}
# about the file or the drawing as a whole, not about the character
JUNK = re.compile(r"^(?:solo(?: focus)?|[1-6]\+?(?:girls?|boys?|others?)|female focus|breasts|(?:upper|lower|full) body|cowboy shot|portrait|close-up|feet out of frame|head out of frame|cropped.*|out of frame|"
                  r".*\b(?:text|signature|watermark|username|logo|artist name|character name|copyright name|web address|commentary|border|virtual youtuber|page number)|dated|sticker|outline|white outline|outside border|"
                  r"official .*|alternate .*|adapted .*|original|highres|absurdres|cosplay|reference sheet|multiple views|variations|speech bubble|no humans|male focus|closed mouth|bare legs|thighs|jewelry|"
                  r"(?:\w+ )?(?:footwear|headwear)|(?:open|striped|plaid|torn) clothes)$", re.I)
CHILD = re.compile(r"^(?:child|loli|shota|toddler|baby|aged down|female child|male child|kindergarten uniform)$", re.I)
SIZES = re.compile(r"^(?:flat chest|(?:small|medium|large|huge|gigantic) breasts)$", re.I)
_lock, _model = threading.Lock(), None


def here():
    return all(os.path.isfile(f) for f in FILES)


def _load():
    global _model
    if _model is None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(2, min(8, (os.cpu_count() or 4) // 2))  # the processor is enough, and the graphics card may be drawing
        with open(FILES[1], encoding="utf8", newline="") as f:
            names = [(r["name"], int(r["category"])) for r in csv.DictReader(f)]
        _model = ort.InferenceSession(FILES[0], o, providers=["CPUExecutionProvider"]), names
    return _model


def scores(im):
    """{tag: how sure}, only general tags: no names of characters."""
    im = im.convert("RGBA")
    side = max(im.size)
    page = Image.new("RGBA", (side, side), "white")
    page.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
    with _lock:
        model, names = _load()
        way = model.get_inputs()[0]
        n = way.shape[1]
        a = np.asarray(page.convert("RGB").resize((n, n), Image.BICUBIC), np.float32)[..., ::-1][None]
        got = model.run(None, {way.name: np.ascontiguousarray(a)})[0][0]
    return {n.replace("_", " "): float(s) for (n, kind), s in zip(names, got) if kind == 0 and s >= SURE and re.search(r"[a-z]{2}", n)}


def _too_much(rating):
    """What only a higher rating shows."""
    order = [x for x in store.RATINGS if x in store.ratings()]
    if rating not in order:
        return set()
    def shows(names):
        return {rules.same(x) for r in names for man in (False, True) for x in rules.rules("rating", r, man).get("details", {"terms": {}})["terms"]}
    at = order.index(rating)
    return shows(order[at + 1:]) - shows(order[:at + 1])


def sorted_out(got, rating=""):
    """The tags in the pieces of a prompt, the surest first. got: {tag: how sure}"""
    if any(CHILD.match(x) for x in got):
        raise store.Problem("This picture seems to show a child. The app only makes adults, so choose another picture.")
    high = _too_much(rating)
    keep = [x for x in sorted(got, key=lambda x: -got[x]) if not (JUNK.match(x) or wall.BACKDROP.match(x) or wall.COMPANY.match(x) or store.YOUNG.search(x) or rules.same(x) in high or rating == "sfw" and wear.BARE.match(x))]
    keep = [x for x in keep if not any(y != x and (y.endswith(" " + x) or y.startswith(x + " ")) for y in keep)]  # "red dress" says more than "dress", "denim shorts" more than "denim"
    single = [set(t.split("|")) for _, _, one, *both in pick.LOOKS if one for t in both if t]
    out, sizes = {k: [] for k in pick.PARTS}, 0
    for x in keep:
        part = pick.sort(x)
        least, most = MANY[part]
        if got[x] < least or len(out[part]) >= most:
            continue
        if part == "look":
            if SIZES.match(x):
                sizes += 1
                if sizes > 1 or x.lower() == "flat chest":
                    continue
            if any(x in s and s & set(out["look"]) for s in single):  # one hair colour, one eye colour
                continue
        out[part].append(re.sub(r"(?<!\\)([()])", r"\\\1", x))
    return out


def tags(path, rel="", rating=""):
    """{look, clothes, pose, actions, special, man} of a picture. rel: a picture of the library, whose words are known."""
    if rel:
        p = store.prompt_of(rel)
        if p["prompt"] and p["source"] == "picture":
            got = pick.cut(p["prompt"], name=os.path.basename(rel).split("_")[0])
            high = _too_much(rating)
            return {**{k: [x for x in v if rules.same(mix.bare(x)) not in high and not (rating == "sfw" and wear.BARE.match(mix.bare(x)))] for k, v in got.items()}, "man": store.man(p["prompt"])}
    if not here():
        return None
    with Image.open(path) as im:
        got = scores(im)
    him = ("1boy" in got or "male focus" in got) and "1girl" not in got
    return {**sorted_out(got, rating), "man": him}
