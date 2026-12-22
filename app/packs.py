"""Prompt files for ratings that somebody downloads or gets from somebody else: a zip file, a folder or single text files.

A pack looks like the prompts folder:
<rating>/rating.txt    the shared prompt and the negative of the rating
<rating>/*.txt         Name | outfit, expression and pose, one file for each theme

Nothing is unpacked as it is: only text with lines the app knows is taken over, under a name the app makes."""
import hashlib
import os
import re
import time
import urllib.request
import zipfile

import mix
import store

MOST, LARGEST, WHOLE = 2000, 5_000_000, 200_000_000  # files in a pack, bytes in a file, bytes together
HEAD = re.compile(r"\s*-{2,}\s*([A-Za-z ]+?)\s*-{2,}\s*")


def _from_zip(p):
    try:
        with zipfile.ZipFile(p) as z:
            rows = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith(".txt") and i.file_size <= LARGEST]
            if len(rows) > MOST or sum(i.file_size for i in rows) > WHOLE:
                raise store.Problem("There is too much in this zip.")
            for i in rows:
                if i.flag_bits & 1:
                    raise store.Problem("This zip has a password. Unpack it first, then choose the folder.")
                yield i.filename.replace("\\", "/").split("/"), z.read(i)
    except (zipfile.BadZipFile, NotImplementedError, EOFError, zipfile.zlib.error):
        raise store.Problem("This zip file is damaged. Download it again.")


def _from_folder(p):
    n = 0
    for d, dirs, files in os.walk(p):
        rel = os.path.relpath(d, p)
        dirs[:] = [] if rel.count(os.sep) >= 4 else sorted(x for x in dirs if not x.startswith("."))
        for f in sorted(files):
            q = os.path.join(d, f)
            if f.lower().endswith(".txt") and os.path.getsize(q) <= LARGEST:
                n += 1
                if n > MOST:
                    raise store.Problem("There are too many files in this folder. Choose the folder of the prompts itself.")
                with open(q, "rb") as h:
                    yield [os.path.basename(os.path.normpath(p)), *([] if rel == "." else rel.split(os.sep)), f], h.read()


def _clean(raw):
    """-> (lines worth keeping, number of prompts, has a shared prompt, number of lines left out)"""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    if "\0" in text:
        return [], 0, False, 0
    out, key, rows, shared, left = [], "", 0, False, 0
    for line in text.splitlines():
        m = HEAD.fullmatch(line)
        if m:
            key = m[1].upper()
        elif not line.strip() or line.lstrip().startswith("#"):
            pass
        elif key != "NEGATIVE" and store.YOUNG.search(store.booru(line.replace("|", ","))):  # adults only. The negative prompt names what must not be there
            left += 1
            continue
        elif key in ("COMMON PROMPT", "NEGATIVE", "ADDITIONAL PROMPTS"):
            shared = shared or key == "COMMON PROMPT"
        elif line.partition("|")[0].strip(" ,!") and line.partition("|")[2].strip(" ,"):
            rows += 1
        else:
            continue  # loose text is not a prompt
        out.append(line.rstrip())
    return (out if rows or shared else []), rows, shared, left


def _rating(name):
    """The name of a rating folder as the app writes it, or ''."""
    if not re.fullmatch(r"[^\W_][\w+ -]{0,39}", name) or name.lower() in mix.KEEP or store.YOUNG.search(re.sub(r"[_-]", " ", name)):
        return ""
    return next((x for x in (*store.ratings(), *store.RATINGS) if x.lower() == name.lower()), name.strip())


def _read(paths):
    """-> ({rating, or '' where it is not clear: {file: (lines, prompts, shared)}}, lines left out)"""
    every = []
    for p in paths or []:
        p = os.path.abspath(str(p))
        if os.path.isdir(p):
            every += _from_folder(p)
        elif p.lower().endswith(".zip") and os.path.isfile(p):
            every += _from_zip(p)
        elif p.lower().endswith(".txt") and os.path.isfile(p) and os.path.getsize(p) <= LARGEST:
            with open(p, "rb") as f:
                every.append(([os.path.basename(p)], f.read()))
        else:
            raise store.Problem("Choose a zip file, a folder or text files.")
    own = {tuple(w[:-1]) for w, _ in every if len(w) > 1 and w[-1].lower() == "rating.txt"}  # a folder with a rating.txt is a rating
    sure = {x.lower() for x in (*store.ratings(), *store.RATINGS)}
    got, left = {}, 0
    for where, raw in every:
        folder = store.inner(where[-2]) if len(where) > 1 else ""
        if folder.lower() in mix.KEEP or "__MACOSX" in where:
            continue
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", where[-1]).strip(" .")
        if name.lower() == "rules.txt":  # the rules of a rating, in the lines of the prompt editor
            every_ = raw.decode("utf-8-sig", "replace").splitlines()
            lines = [x.rstrip() for x in every_ if x.lstrip().startswith("#") or not store.YOUNG.search(store.booru(x))]
            rows, shared, out = 0, True, len(every_) - len(lines)
        else:
            lines, rows, shared, out = _clean(raw)
        left += out
        if lines and not store.YOUNG.search(re.sub(r"[_-]", " ", name)):
            rating = _rating(folder) if folder.lower() in sure or tuple(where[:-1]) in own else ""
            got.setdefault(rating, {})[name] = (lines, rows, shared)
    if not got:
        raise store.Problem("No prompt files for ratings were found here. A pack has a folder for each rating, with text files inside.")
    return got, left


def _place(rating, name):
    """Where a file goes: the file of the same theme, if there is one. -> (path, is it there)"""
    d = os.path.join(store.settings()["prompts"], rating)
    have = sorted(x for x in os.listdir(d) if x.lower().endswith(".txt")) if os.path.isdir(d) else []
    if name.lower() in store.FIXED:
        f = next((x for x in have if x.lower() == name.lower()), None)
    else:
        theme = mix.theme_of(name, rating).lower(), mix.for_men(name)
        f = next((x for x in have if x.lower() not in store.FIXED and (mix.theme_of(x, rating).lower(), mix.for_men(x)) == theme), None)
    return os.path.join(d, f or name), f is not None


def look(paths):
    """What is in a pack, before anything is changed."""
    got, left = _read(paths)
    here = store.ratings()
    return {"ratings": [{"name": r, "files": len(fs), "prompts": sum(x[1] for x in fs.values()), "new": r not in here,
                         "there": sum(_place(r, f)[1] for f in fs) if r else 0} for r, fs in sorted(got.items())],
            "left": left, "choices": list(dict.fromkeys([*store.RATINGS, *here]))}


def _row(line):
    a, _, b = line.strip().lstrip("! ").partition("|")
    return tuple(" ".join(x.strip(" ,").split()).lower() for x in (a, b))


def _added(was, lines):
    """A file with the prompts of the pack that are not in it yet. -> (lines, how many are new)"""
    now = was.decode("utf-8-sig", "replace").splitlines()
    have, new = {_row(x) for x in now if "|" in x}, []
    for x in lines:
        if HEAD.fullmatch(x):
            break
        if "|" in x and not x.lstrip().startswith("#") and _row(x) not in have:
            have.add(_row(x))
            new.append(x)
    at = next((i for i, x in enumerate(now) if HEAD.fullmatch(x)), len(now))  # prompts stand above the shared part
    return [*now[:at], *new, *now[at:]], len(new)


def take(paths, rating="", replace=False):
    """Adds a pack. A file that is there gets the new lines only, or is replaced; the old one goes to data/removed."""
    got, left = _read(paths)
    if "" in got:
        if rating not in {*store.RATINGS, *store.ratings()}:
            raise store.Problem("Choose the rating these files are for.")
        for f, x in got.pop("").items():
            got.setdefault(rating, {}).setdefault(f, x)
    files = prompts = 0
    old = os.path.join(store.DATA, "removed", "prompts_" + time.strftime("%Y%m%d_%H%M%S"))
    with store.lock:
        for r, fs in got.items():
            for name, (lines, rows, _) in fs.items():
                p, there = _place(r, name)
                if there:
                    with open(p, "rb") as f:
                        was = f.read()
                    if replace:
                        q = os.path.join(old, r, os.path.basename(p))
                        os.makedirs(os.path.dirname(q), exist_ok=True)
                        with open(q, "wb") as f:
                            f.write(was)
                    elif name.lower() in store.FIXED:
                        continue  # the person's own shared prompt and rules stay
                    else:
                        lines, rows = _added(was, lines)
                        if not rows:
                            continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p + ".part", "w", encoding="utf8") as f:
                    f.write("\n".join(lines) + "\n")
                os.replace(p + ".part", p)
                files, prompts = files + 1, prompts + rows
    return {"ratings": sorted(got), "files": files, "prompts": prompts, "left": left}


# ---------------------------------------------------------------- the optional R and 18+ prompts
# One fixed file of one fixed version, so nothing else can come in this way. After tools/pack_prompts.py,
# put the new commit, size and fingerprint here.
EXTRA = {"url": "https://raw.githubusercontent.com/edgeofsanity76/SpaceLemon/87ffe85769b243e7c7f03b0a413d969533ed7603/optional-prompts-18plus/SpaceLemon-optional-prompts-18plus.zip",
         "page": "https://github.com/edgeofsanity76/SpaceLemon/tree/main/optional-prompts-18plus",
         "size": 188210, "sha256": "38aab0e18087be44530bac91d06015a97894c9f2c9becc15aeda65396f88d539", "ratings": ("nsfw+", "nsfw++")}


def extra():
    """Where the optional prompts come from, and whether they are here."""
    here = {x.lower() for x in store.ratings()}
    return {"page": EXTRA["page"], "host": "github.com", "size": EXTRA["size"], "here": all(r in here for r in EXTRA["ratings"]),
            "some": any(r in here for r in EXTRA["ratings"])}


def get_extra(agreed):
    """Downloads the optional prompts and adds them. Files of these ratings that are there are replaced;
    the old ones go to data/removed, so changes of the person's own can be found again."""
    if agreed is not True:
        raise store.Problem("Nothing is downloaded before you agree.")
    try:
        with urllib.request.urlopen(urllib.request.Request(EXTRA["url"], headers={"User-Agent": "SpaceLemon-Studio"}), timeout=60) as r:
            raw = r.read(EXTRA["size"] + 1)
    except OSError as e:
        raise store.Problem(f"The download did not work: {getattr(e, 'reason', e)}. Check the internet connection and try again.") from None
    if len(raw) != EXTRA["size"] or hashlib.sha256(raw).hexdigest() != EXTRA["sha256"]:
        raise store.Problem("The downloaded file is not the one this version of the app expects, so it was not used.")
    d = os.path.join(store.DATA, "downloads")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "SpaceLemon-optional-prompts-18plus.zip")
    with open(p, "wb") as f:
        f.write(raw)
    try:
        return take([p], "", True)
    finally:
        os.remove(p)
