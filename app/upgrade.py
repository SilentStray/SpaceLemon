"""Brings what an older version of the app made up to date, by itself and once for every library.

Older pictures don't have their prompt with them: the app looked it up in the lists every time. Now it is written into the
picture, in separate tags that Create can show. The drawing itself, and the date of the file, stay as they are.
In the lists, a tag in plain brackets gets the influence that the brackets stood for: (red hair) becomes (red hair:1.1)."""
import json
import os
import re
import shutil
import time

import mix
import pick
import store

VERSION = 1
PLAIN = re.compile(r"^\(([^():{}]+)\)$")


def tag(x):
    m = PLAIN.match(x.strip())
    return f"({m[1].strip()}:1.1)" if m else x.strip()


def clean(prompt, theme="", name=""):
    """The same tags in the new way of writing. Without the name of the theme: its own words come from the Prompts tab."""
    same, out = lambda x: re.sub(r"[\W_]", "", x).lower(), []
    for x in pick.words(prompt):
        if same(x) in (same(theme), same(name)) and same(x) or x.lower() == "{name}":
            continue
        if (x := tag(x)) not in out:
            out.append(x)
    return ", ".join(out)


def _mark(i):
    return os.path.join(store.DATA, *(["libraries", i] if i else []), "upgrade.json")


def lists():
    """The prompt lists. Returns how many lines changed. The files as they were are kept in data/before_upgrade."""
    mark = os.path.join(store.DATA, "upgrade_lists.json")
    if store.read_json(mark, {}).get("version", 0) >= VERSION:
        return 0
    root, n = store.settings()["prompts"], 0
    with store.lock, mix.lock:
        for kind in ("characters", *store.ratings()):
            d = os.path.join(root, kind)
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                p = os.path.join(d, f)
                if not f.lower().endswith(".txt") or f.lower() == "rating.txt":
                    continue
                with open(p, encoding="utf-8-sig") as t:
                    was = t.read().splitlines()
                now = []
                for line in was:
                    a, bar, b = line.partition("|")
                    if bar and not line.lstrip().startswith("#") and any(PLAIN.match(x.strip()) for x in b.split(",")):
                        line = f"{a}{bar} {', '.join(tag(x) for x in b.split(',') if x.strip())}"
                    now.append(line)
                if now != was:
                    keep = os.path.join(store.DATA, "before_upgrade", kind, f)
                    if not os.path.exists(keep):
                        os.makedirs(os.path.dirname(keep), exist_ok=True)
                        shutil.copy2(p, keep)
                    mix.write(p, "\n".join(now) + "\n")
                    n += sum(x != y for x, y in zip(was, now))
        store.write_json(mark, {"version": VERSION, "lines": n})
    return n


def picture(path, rel):
    """Writes the prompt into one picture. True: written, False: it has one, None: not known what this picture was made with."""
    with store.lock:
        with store.Image.open(path) as im:
            if im.info.get("spacelemon"):
                return False
        p = store.prompt_at(path, rel)
        parts = rel.split("/")
        words = clean(p.get("prompt"), parts[0], parts[1].replace("_", " ") if len(parts) > 2 else "")
        if p["source"] != "list" or not words:
            return None
        with open(path, "rb") as f:
            raw = store._with_note(f.read(), {"prompt": words, "common": p["common"], "negative_how": "", "negative_own": ""})
        s, tmp = os.stat(path), path + ".tmp"
        try:
            with open(tmp, "wb") as f:
                f.write(raw)
            with store.Image.open(tmp) as a, store.Image.open(path) as b:
                if a.size != b.size or a.mode != b.mode or json.loads(a.info["spacelemon"])["prompt"] != words:
                    raise OSError("the copy is not the same")
            os.utime(tmp, ns=(s.st_atime_ns, s.st_mtime_ns))
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return True


def library(x, stop=lambda: False):
    """All pictures of one library. Returns what happened, or None when it was done before or its folder is not there."""
    if store.read_json(_mark(x["id"]), {}).get("version", 0) >= VERSION or not os.path.isdir(x["path"]):
        return None
    got = {"version": VERSION, "written": 0, "ready": 0, "unknown": 0}
    failed = 0
    for d, _, fs in os.walk(x["path"]):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), x["path"]).replace(os.sep, "/")
            if not f.lower().endswith(".png") or "/" not in rel:
                continue
            if stop():
                return {**got, "stopped": True}
            try:
                r = picture(os.path.join(d, f), rel)
                got["written" if r else "ready" if r is False else "unknown"] += 1
            except (OSError, ValueError, SyntaxError, store.Problem) as e:  # in use, damaged, or it was moved just now: the next start tries again
                failed += os.path.exists(os.path.join(d, f))
                print("upgrade", rel, type(e).__name__)
            time.sleep(.002)
    if failed and store.read_json(_mark(x["id"]), {}).get("tries", 0) < 3:
        store.write_json(_mark(x["id"]), {"tries": store.read_json(_mark(x["id"]), {}).get("tries", 0) + 1, "failed": failed})
    else:
        store.write_json(_mark(x["id"]), {**got, "failed": failed})
    return {**got, "failed": failed}


def everything(stop=lambda: False):
    """At every start, and after a library was added. What is up to date is left alone."""
    n = lists()
    if n:
        print("upgrade: lines in the prompt lists", n)
    for x in store.libraries():
        if stop():
            return
        r = library(x, stop)
        if r:
            print("upgrade:", x["id"] or "first library", r)
