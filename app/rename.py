"""Gives a character another name, everywhere the name is used: the prompt lists, and the pictures, choices and sheets of every library."""
import os
import re
import time

import mix
import store
import wall

BAD = re.compile(r"[|,<>:\"/\\?*\x00-\x1f()\[\]{}]")


def check(old, new):
    new = " ".join(str(new or "").split())
    if not re.search(r"[^\W\d_]", new) or not store.slug(new):
        raise store.Problem("Give the character a name with letters.")
    if BAD.search(new) or len(new) > 60:
        raise store.Problem("Use a name of up to 60 letters, without commas, brackets or slashes.")
    if store.YOUNG.search(new):
        raise store.Problem("These characters are adults only. Choose another name.")
    if new == old:
        raise store.Problem("That is the name this character has now.")
    if re.search(r"_(" + "|".join(re.escape(store.slug(x)) for x in store.known()) + r")(_|$)", store.slug(new), re.I):
        raise store.Problem("The name of a rating can't be part of the name.")
    a, b = store._plain(old), store._plain(new)
    if not b:
        raise store.Problem("Give the character a name with letters.")
    if a != b and (any(store._plain(n) == b for n in mix.data().people) or any(b in store._pictured(x["path"]) for x in store.libraries()) or b in store._pictured(wall.root())):
        raise store.Problem(f"There is already a character called {new}. Choose another name.")
    return new


def _swap(x, places):
    """Every place of a picture in saved choices, sheets and drafts."""
    if isinstance(x, str):
        return places.get(x, x)
    if isinstance(x, list):
        return [_swap(y, places) for y in x]
    if isinstance(x, dict):
        return {k: _swap(v, places) for k, v in x.items()}
    return x


def _move(a, b, done):
    for i in range(5):
        try:
            os.rename(a, b)
            break
        except PermissionError:  # shown in the window, or looked at by a virus scanner
            if i == 4:
                raise
            time.sleep(.3)
    done.append((a, b))


def _pictures(root, old, new, done):
    """The folders and files of the character below one folder. Returns {old place: new place}."""
    places, was, now = {}, store.slug(old), store.slug(new)
    head = re.compile(re.escape(was) + r"(?=_)", re.I)
    for theme in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        top = os.path.join(root, theme)
        for name in os.listdir(top) if os.path.isdir(top) else []:
            here = os.path.join(top, name)
            if store._plain(name) != store._plain(old) or not os.path.isdir(here):
                continue
            there = os.path.join(top, now)
            if name != now:
                _move(here, there, done)
            for d, _, fs in os.walk(there):
                for f in fs:
                    g = head.sub(lambda m: now, f, 1) if head.match(f) else f
                    sub = os.path.relpath(d, there).replace(os.sep, "/")
                    sub = "" if sub == "." else sub + "/"
                    if g != f:
                        _move(os.path.join(d, f), os.path.join(d, g), done)
                    places[f"{theme}/{name}/{sub}{f}"] = f"{theme}/{now}/{sub}{g}"
    return places


def _lists(old, new):
    mix.rename_intimate(old, new)
    root = store.settings()["prompts"]
    for kind in ("characters", *store.ratings()):
        d = os.path.join(root, kind)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.lower().endswith(".txt") or f.lower() == "rating.txt":
                continue
            p = os.path.join(d, f)
            with open(p, encoding="utf-8-sig") as t:
                was = t.read().splitlines()
            now = []
            for line in was:
                a, bar, b = line.partition("|")
                if bar and not line.lstrip().startswith("#"):
                    first, comma, rest = a.partition(",")
                    m = re.match(r"^([\s!]*)(.*?)((?: \(\d+\))?\s*)$", first)
                    if store._plain(m[2]) == store._plain(old):
                        line = f"{m[1]}{new}{m[3]}{comma}{rest}{bar}{b}"
                now.append(line)
            if now != was:
                mix.write(p, "\n".join(now) + "\n")


def rename(old, new):
    """Returns (the new name, {library id: {old place: new place}}). When a file is in use, everything goes back."""
    old = " ".join(str(old or "").split())
    with store.lock, mix.lock:
        new = check(old, new)
        libs = store.libraries()
        far = [x["name"] for x in libs if not os.path.isdir(x["path"])]
        if far:
            raise store.Problem(f"The folder of the library {far[0]} was not found, so the name can't change there. Connect its drive, or take it off the list in Manage libraries.")
        person = next((n for n in mix.data().people if store._plain(n) == store._plain(old)), None)
        if not person and not any(store._plain(old) in store._pictured(x["path"]) for x in libs):
            raise store.Problem("That character was not found.")
        done, places = [], {}
        faces = os.path.join(store.DATA, "faces")
        a, b = (store.slug(x).lower() + ".png" for x in (old, new))
        try:
            for x in libs:
                places[x["id"]] = _pictures(x["path"], old, new, done)
                _pictures(os.path.join(_own(x), "removed"), old, new, done)
            _pictures(wall.root(), old, new, done)
            if a != b and os.path.isfile(os.path.join(faces, a)):
                if os.path.exists(os.path.join(faces, b)):  # left over from somebody who is gone
                    _move(os.path.join(faces, b), os.path.join(faces, f"{b[:-4]} ({time.time_ns()}).png"), done)
                _move(os.path.join(faces, a), os.path.join(faces, b), done)
        except OSError:
            for x, y in reversed(done):
                try:
                    os.rename(y, x)
                except OSError:
                    print("rename: could not put back", y)
            raise store.Problem("One of the pictures is in use, so the name was not changed. Close programs that show it, and try again.")
        _lists(old, new)
        for x in libs:
            _choices(_own(x), old, new, places[x["id"]])
            f = store._people_file(x["id"])
            s = store.read_json(f, {})
            if s:
                store.write_json(f, {k: [new if store._plain(str(n)) == store._plain(old) else n for n in v] if k in ("names", "born", "gone") and v else v for k, v in s.items()})
    return new, places, {"made:" + a: "made:" + b}


def _own(x):
    return os.path.join(store.DATA, *(["libraries", x["id"]] if x["id"] else []))


def _choices(d, old, new, places):
    a, b = old.lower(), new.lower()
    p = os.path.join(d, "faces.json")
    if rows := store.read_json(p, {}):
        store.write_json(p, {b if k == a else k: _swap(v, places) for k, v in rows.items()})
    p = os.path.join(d, "clothes.json")
    if rows := store.read_json(p, {}):
        key = lambda n: store.slug(n).replace("_", " ").lower() + "|"
        store.write_json(p, {key(new) + k[len(key(old)):] if k.startswith(key(old)) else k: _swap(v, places) for k, v in rows.items()})
    p = os.path.join(d, "favourites.json")
    if fav := store.read_json(p, {}):
        fav = _swap(fav, places)
        store.write_json(p, {**fav, "people": [b if x == a else x for x in fav.get("people", [])]})
    p = os.path.join(d, "collections.json")
    if rows := store.read_json(p, {}):
        store.write_json(p, _swap(rows, places))
    d = os.path.join(d, "sheets")
    for f in os.listdir(d) if os.path.isdir(d) else []:
        if f.endswith(".json") and (s := store.read_json(os.path.join(d, f), None)):
            new_ = _swap(s, places)
            if new_ != s:
                store.write_json(os.path.join(d, f), new_)


def draft(j, old, new, places, made):
    """The same for a picture that waits in Create. True when it changed."""
    was, mine = dict(j), {**places.get(j.get("library") or "", {}), **made}
    for k, v in was.items():
        if k not in ("prompt", "common", "negative", "full", "full_negative"):
            j[k] = _swap(v, mine)
    if store._plain(str(j.get("title") or "")) == store._plain(old):
        j["title"] = new
        a = store.slug(old) + "_"
        if str(j.get("stem") or "").lower().startswith(a.lower()):
            j["stem"] = store.slug(new) + "_" + j["stem"][len(a):]
    return j != was
