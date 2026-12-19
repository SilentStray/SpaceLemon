"""Exporting characters: their pictures as transparent PNG files, a headshot and a text file about them."""
import os
import re
import shutil
import zipfile

from PIL import Image

import heads
import mix
import store

TO = os.path.join(store.HOME, "Exported characters")


def _clean(raw):
    """The bytes of a PNG without any text in it, such as the prompt."""
    out, i = [raw[:8]], 8
    while i < len(raw):
        n = int.from_bytes(raw[i:i + 4], "big") + 12
        if raw[i + 4:i + 8] not in (b"tEXt", b"iTXt", b"zTXt"):
            out.append(raw[i:i + n])
        i += n
    return b"".join(out)


def _free(name, end=""):
    """A name that is not used yet: nothing is ever overwritten."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .") or "character"
    n, p = 1, os.path.join(TO, name + end)
    while os.path.exists(p):
        n += 1
        p = os.path.join(TO, f"{name} ({n}){end}")
    return p


def about(name, rows, prompts):
    p = next((x for n, x in mix.data().people.items() if n.lower() == name.lower()), {})
    lines = [name] + [f"{a}: {b}" for a, b in (("Job", p.get("job")), ("Theme", p.get("theme"))) if b]
    if prompts and p.get("look"):
        lines.append("Look: " + p["look"])
    lines += ["", f"Pictures: {len(rows)}"]
    for x in rows:
        lines += ["", "/".join((x["rating"], x["theme"], x["f"].split("/")[-1]))]
        if prompts:
            q = store.prompt_of(x["f"])
            if q["source"] in ("picture", "list"):
                lines += [f"  {k}: {q[v]}" for k, v in (("Prompt", "prompt"), ("Shared prompt", "common"), ("Negative", "negative"), ("Seed", "seed"), ("Model", "model")) if q.get(v)]
    return "\n".join(lines) + "\n"


def run(files, ratings, prompts=True, zipped=False):
    want = set(files)
    rows = [x for x in store.library() if x["f"] in want and x["rating"] in set(ratings)]
    if not rows:
        raise store.Problem("There is nothing to export. Tick at least one rating.")
    people = {}
    for x in rows:
        people.setdefault(x["name"], []).append(x)
    os.makedirs(TO, exist_ok=True)
    made = []
    try:
        for name, mine in people.items():
            d = _free(name)
            os.makedirs(d)
            made.append(d)
            for x in mine:
                to = os.path.join(d, x["rating"], x["theme"])
                os.makedirs(to, exist_ok=True)
                with open(store.sticker_path(x["f"]), "rb") as f:
                    raw = f.read()
                with open(os.path.join(to, x["f"].split("/")[-1]), "xb") as f:
                    f.write(raw if prompts else _clean(raw))
                film = os.path.splitext(store.sticker_path(x["f"]))[0] + ".webp"
                if os.path.isfile(film):
                    shutil.copyfile(film, os.path.join(to, os.path.splitext(x["f"].split("/")[-1])[0] + ".webp"))
            best = next((x for x in mine if x.get("head")), None) or max(mine, key=lambda x: (x["rating"] == "sfw", x["t"]))
            with Image.open(store.sticker_path(best["f"])) as im:
                heads.crop(im, 512)[0].save(os.path.join(d, "headshot.png"))
            with open(os.path.join(d, "character.txt"), "w", encoding="utf-8-sig") as f:
                f.write(about(name, mine, prompts))
        out = made[0] if len(made) == 1 else TO
        if zipped:
            out = _free(os.path.basename(made[0]) if len(made) == 1 else f"{len(made)} characters", ".zip")
            with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_STORED) as z:  # PNG files do not get smaller
                for d in made:
                    for r, _, fs in os.walk(d):
                        for f in fs:
                            p = os.path.join(r, f)
                            z.write(p, os.path.relpath(p, TO))
            os.replace(out + ".part", out)
    except BaseException:
        for d in made:
            shutil.rmtree(d, ignore_errors=True)
        raise
    if zipped:  # only the zip is wanted: the folders were made just now
        for d in made:
            shutil.rmtree(d, ignore_errors=True)
    return {"folder": out, "pictures": len(rows), "people": len(made)}
