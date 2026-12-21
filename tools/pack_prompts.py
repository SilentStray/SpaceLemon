"""Puts the optional prompt files (18+) in one zip, which the app downloads with "Get R and 18+" or reads
with Import prompts. Run it after changing those files: it first makes them fit the app (see tidy), then
prints the size and fingerprint that app/packs.py must name."""
import hashlib
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "optional-prompts-18plus")
ZIP = os.path.join(DIR, "SpaceLemon-optional-prompts-18plus.zip")


def files():
    """{name in the zip: text}. Line ends are the same on every computer, so the zip is too."""
    out = {}
    for r in sorted(x for x in os.listdir(DIR) if os.path.isdir(os.path.join(DIR, x))):
        for f in sorted(os.listdir(os.path.join(DIR, r))):
            with open(os.path.join(DIR, r, f), "rb") as h:
                out[f"{r}/{f}"] = h.read().replace(b"\r\n", b"\n")
    return out


def tidy():
    """A rating says what a character wears and does, never how they look: that belongs to the character, and
    is fixed once a picture is saved. So look words (hair, eyes, body) leave the lines, lines that were only
    looks go, and lines that are the same twice go. Lines about the young go too. -> {what: how many}"""
    import mix
    import packs
    import store
    out = {"looks taken out": 0, "lines that were only looks": 0, "lines twice": 0, "lines about the young": 0}
    for r in sorted(x for x in os.listdir(DIR) if os.path.isdir(os.path.join(DIR, x))):
        for name in sorted(os.listdir(os.path.join(DIR, r))):
            p = os.path.join(DIR, r, name)
            with open(p, encoding="utf-8-sig") as h:
                lines = h.read().splitlines()
            keep, seen, part = [], set(), ""
            for line in lines:
                m = packs.HEAD.fullmatch(line)
                if m:
                    part = m[1].upper()
                if m or part not in ("", "OUTFITS") or not line.strip() or line.lstrip().startswith("#") or "|" not in line:
                    keep.append(line)  # the shared part, headings and notes stay as they are
                    continue
                if store.YOUNG.search(store.booru(line.replace("|", ","))):
                    out["lines about the young"] += 1
                    continue
                who, _, rest = line.partition("|")
                words = [x.strip() for x in rest.split(",") if x.strip()]
                plain = [x for x in words if not (mix.LOOK.match(mix.bare(x)) or mix.BODY.match(mix.bare(x)))]
                out["looks taken out"] += len(words) - len(plain)
                if not plain:
                    out["lines that were only looks"] += 1
                    continue
                row = (who.strip().lower(), ", ".join(plain).lower())
                if row in seen:
                    out["lines twice"] += 1
                    continue
                seen.add(row)
                keep.append(f"{who.strip()} | {', '.join(plain)}")
            with open(p, "w", encoding="utf8", newline="\n") as h:
                h.write("\n".join(keep) + "\n")
    return out


if __name__ == "__main__":
    print(tidy())
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files().items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)
    with open(ZIP, "rb") as h:
        print(ZIP, os.path.getsize(ZIP), hashlib.sha256(h.read()).hexdigest())
