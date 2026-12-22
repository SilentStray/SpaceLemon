"""Looking after what the person made: removed pictures, collections, a backup, and the space on the disk."""
import os
import re
import shutil
import time
import zipfile

import sheets
import store


def size_of(top):
    """(bytes, files) of a file or folder. A file that is also in another folder of this computer (a hard link) takes no room of its own."""
    if os.path.isfile(top):
        s = os.stat(top)
        return (0 if s.st_nlink > 1 else s.st_size), 1
    total = n = 0
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if not os.path.islink(os.path.join(d, x)) and not os.path.isjunction(os.path.join(d, x))]
        for f in files:
            try:
                s = os.stat(os.path.join(d, f))
            except OSError:
                continue
            total += 0 if s.st_nlink > 1 else s.st_size
            n += 1
    return total, n


# ---------------------------------------------------------------- pictures that were removed
STAMP = re.compile(r" \(\d{9,}\)$")


def _kept(root):
    """The pictures, and the animations without a picture, in the folder of the removed ones."""
    for d, dirs, files in os.walk(root):
        if os.path.normcase(d) == os.path.normcase(root):  # sheets, poses, wallpapers and prompts are kept there too
            dirs[:] = [x for x in dirs if x[:1] != "_" and x != "wallpapers" and not x.startswith("prompts_")]
        have = {f.lower() for f in files}
        for f in files:
            stem, end = os.path.splitext(f)
            if end.lower() == ".png" or end.lower() == ".webp" and stem.lower() + ".png" not in have:
                yield os.path.join(d, f)


def removed():
    root, names, pat = store.own("removed"), store.known(), store._file_pattern(tuple(store.known()))
    out = []
    for p in _kept(root):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        sub, (stem, end) = rel.split("/")[:-1], os.path.splitext(os.path.basename(p))
        m, s = pat.match(STAMP.sub("", stem)), os.stat(p)
        out.append({"f": rel, "name": (sub[1] if len(sub) > 1 and sub[1] not in names else m[1] if m else stem).replace("_", " "), "theme": sub[0] if sub else "",
                    "rating": next((x for x in reversed(sub) if x in names), ""), "t": max(s.st_mtime, s.st_ctime), "film": end.lower() == ".webp", "moves": os.path.isfile(p[:-4] + ".webp")})
    return sorted(out, key=lambda x: -x["t"])


def removed_path(rel):
    p = store.inside(store.own("removed"), rel)
    if not p.lower().endswith((".png", ".webp")) or not os.path.isfile(p):
        raise store.Problem("That picture is no longer there.")
    return p


def put_back(files):
    """Removed pictures go back to where they were, with their animation. When that place is taken they get a number of their own. -> their places"""
    out, root = [], store.settings()["library"]
    for rel in files:
        src = removed_path(rel)
        stem, end = os.path.splitext(rel)
        to = STAMP.sub("", stem)
        dst = store.inside(root, to + end)
        if end.lower() == ".webp":
            if os.path.exists(dst) or not os.path.isfile(dst[:-5] + ".png"):
                raise store.Problem("The picture of this animation is not in Characters, or it has another animation now.")
        else:
            m, n = re.match(r"(.*_)(\d{5,})(_?)$", to), 0
            while os.path.exists(dst) or os.path.exists(os.path.splitext(dst)[0] + ".webp"):
                n += 1
                dst = store.inside(root, (f"{m[1]}{int(m[2]) + n:05}{m[3]}" if m else f"{to}_{n + 1}") + end)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)
        film = os.path.splitext(src)[0] + ".webp"
        if end.lower() == ".png" and os.path.isfile(film):
            shutil.move(film, os.path.splitext(dst)[0] + ".webp")
        out.append(os.path.relpath(dst, root).replace(os.sep, "/"))
    return out


def wipe(files):
    """Deletes removed pictures for good. Only from the folder of the removed ones."""
    for rel in files:
        p = removed_path(rel)
        film = os.path.splitext(p)[0] + ".webp"
        os.remove(p)
        if film != p and os.path.isfile(film):
            os.remove(film)
    return len(files)


def delete(files, person="", off_sheets=False, good=False):
    """Pictures, or a character with all pictures, leave the open library: to the removed pictures, or for good. One that is on a sheet stays, unless it may come off.
    -> {kept: what undo() needs, n: how many went, stay: [why one stays]}"""
    kept, stay, n = [], [], 0
    if person:
        files = [x["f"] for x in store.library() if store._plain(x["name"]) == store._plain(person)]
    for f in dict.fromkeys(files):
        used = sheets.users_of(f)
        if used and not off_sheets:
            stay.append(f"It is on the sheet {used[0]}.")
            continue
        try:
            to = store.remove(f)
        except (OSError, store.Problem) as e:
            stay.append(str(e) if isinstance(e, store.Problem) else "It is in use by another program.")
            continue
        n += 1
        kept.append({"kept": to, "f": f, "slots": sheets.take_off(f) if used else []})
        if good:
            try:
                wipe([to])
            except OSError:
                stay.append("It is in use by another program, so it is under Removed pictures.")
    store.library_changed()
    if person and not stay:
        store.drop_person(person)
    return {"kept": [] if good else kept, "n": n, "stay": stay}


def undo_delete(kept, person=""):
    if person:
        store.drop_person(person, back=True)
    for x in kept:
        store.restore(x["kept"], x["f"])
        sheets.put_on(x.get("slots") or [])


# ---------------------------------------------------------------- collections: groups of pictures across themes and ratings
def collections():
    return store.read_json(store.own("collections.json"), {})


def _title(name):
    name = " ".join(str(name or "").split())[:60]
    if not name:
        raise store.Problem("Give the collection a name first.")
    return name


def collect(name, files, on=True):
    """Puts pictures in a collection, which is made when it is not there yet, or takes them out. -> its name"""
    with store.lock:
        name, rows = _title(name), collections()
        name = next((x for x in rows if x.lower() == name.lower()), name)
        new = [f for f in files if os.path.isfile(store.sticker_path(f))]
        have = [f for f in rows.get(name, []) if f not in new]
        rows[name] = have + new if on else have
        store.write_json(store.own("collections.json"), rows)
    return name


def rename_collection(old, new):
    with store.lock:
        rows, new = collections(), _title(new)
        if old not in rows:
            raise store.Problem("That collection was not found.")
        if any(x.lower() == new.lower() and x != old for x in rows):
            raise store.Problem("There is a collection with that name already.")
        store.write_json(store.own("collections.json"), {new if k == old else k: v for k, v in rows.items()})
    return new


def drop_collection(name):
    with store.lock:
        rows = collections()
        rows.pop(name, None)
        store.write_json(store.own("collections.json"), rows)


# ---------------------------------------------------------------- backup
NOW = {"busy": False, "what": "", "done": 0, "total": 0, "error": "", "note": ""}
FOLDER = "SpaceLemon Studio backup"
SMALL = ("settings.json", "detailers.json", "faces.json", "clothes.json", "favourites.json", "collections.json", "characters.json", "times.json")
ZIP = re.compile(r"prompts and settings ([\d-]+ \d+)\.zip")


def _libraries():
    """(name of its folder in the backup, where it is) of every library that is there."""
    out, used = [], set()
    for x in store.libraries():
        if os.path.isdir(x["path"]):
            n = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", x["name"]).strip(" .") or "library"
            while n.lower() in used:
                n += " 2"
            used.add(n.lower())
            out.append((n, x["path"]))
    return out


def _small():
    """The small files that change all the time: settings, sheets, poses, favourites, and the prompts. -> (path, name in the zip)"""
    prompts = store.settings()["prompts"]
    for d, _, fs in os.walk(prompts):
        for f in fs:
            p = os.path.join(d, f)
            yield p, "prompts/" + os.path.relpath(p, prompts).replace(os.sep, "/")
    for d, dirs, fs in os.walk(store.DATA):
        top = os.path.relpath(d, store.DATA).split(os.sep)[0]
        dirs[:] = [x for x in dirs if x in ("libraries", "sheets", "poses", "faces", "wardrobe")] if top == "." else [x for x in dirs if x not in ("removed", "heads")]
        for f in fs:
            if top != "." or f in SMALL:
                p = os.path.join(d, f)
                yield p, "data/" + os.path.relpath(p, store.DATA).replace(os.sep, "/")


def _pack(to):
    with zipfile.ZipFile(to + ".part", "w", zipfile.ZIP_DEFLATED) as f:
        for p, name in _small():
            f.write(p, name)
    os.replace(to + ".part", to)


def _place(to):
    if not to or not os.path.isdir(str(to)):
        raise store.Problem("That folder was not found. Is the drive connected?")
    to = os.path.abspath(str(to))
    if os.path.basename(to).lower() != FOLDER.lower():
        to = os.path.join(to, FOLDER)
    for p in (store.HOME, *(x["path"] for x in store.libraries())):
        if (os.path.normcase(to) + os.sep).startswith(os.path.normcase(os.path.abspath(p)) + os.sep):
            raise store.Problem("Choose a folder outside the app, best on another drive.")
    return to


def _pairs(a, b):
    for d, _, fs in os.walk(a):
        for f in fs:
            if not f.endswith((".part", ".tmp")):
                p = os.path.join(d, f)
                yield p, os.path.join(b, os.path.relpath(p, a))


def _copy(p, q):
    """Through a file with another name, so a copy that is cut short never looks complete."""
    os.makedirs(os.path.dirname(q), exist_ok=True)
    shutil.copy2(p, q + ".part")
    os.replace(q + ".part", q)


def _same(p, q):
    try:
        a, b = os.stat(p), os.stat(q)
    except OSError:
        return False
    return a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) < 3  # some drives keep the time in steps of two seconds


def _copy_all(todo, to):
    need = sum(os.path.getsize(p) for p, _ in todo)
    if shutil.disk_usage(to).free < need + 200 * 1024 ** 2:
        raise store.Problem(f"There is not enough room on that drive. {need / 1024 ** 3:.1f} GB is needed.")
    NOW.update(what="Copying pictures", total=len(todo))
    for p, q in todo:
        if os.path.isfile(p):  # it can be removed meanwhile
            _copy(p, q)
        NOW["done"] += 1


def _work(fn):
    """Runs a backup or the way back, and keeps in NOW how far it is."""
    if NOW["busy"]:
        raise store.Problem("A backup is already running.")
    NOW.update(busy=True, what="Looking for what is new", done=0, total=0, error="", note="")
    try:
        NOW["note"] = fn()
    except store.Problem as e:
        NOW["error"] = str(e)
    except (OSError, zipfile.BadZipFile) as e:
        NOW["error"] = "The drive is full." if getattr(e, "winerror", 0) == 112 else f"It stopped: {getattr(e, 'strerror', None) or e}."
    finally:
        NOW["busy"] = False


def backup(to):
    """Copies what is new or changed. Nothing in the backup is deleted, so a picture that was removed here stays there."""
    def run():
        place = _place(to)
        todo = [x for name, path in _libraries() for x in _pairs(path, os.path.join(place, "libraries", name))]
        if os.path.isdir(store.settings()["wallpapers"]):
            todo += _pairs(store.settings()["wallpapers"], os.path.join(place, "wallpapers"))
        todo = [(p, q) for p, q in todo if not _same(p, q)]
        os.makedirs(os.path.join(place, "libraries"), exist_ok=True)
        _copy_all(todo, place)
        NOW["what"] = "Saving prompts, sheets and settings"
        _pack(os.path.join(place, f"prompts and settings {time.strftime('%Y-%m-%d %H%M%S')}.zip"))
        store.save_settings(backup=os.path.dirname(place), backup_at=time.time())
        return f"{len(todo)} new or changed files copied." if todo else "Nothing new: everything was in the backup already."
    _work(run)


def _zips(to):
    return sorted((f for f in os.listdir(to) if ZIP.fullmatch(f)), reverse=True)


def _missing(to):
    """What is in the backup but not here."""
    have = dict(_libraries())
    tops = [(os.path.join(to, "libraries", n), have.get(n) or os.path.join(store.HOME, "libraries", n)) for n in os.listdir(os.path.join(to, "libraries"))]
    return [(p, q) for a, b in [*tops, (os.path.join(to, "wallpapers"), store.settings()["wallpapers"])] for p, q in _pairs(a, b) if not os.path.exists(q)]


def look(to):
    """What is in a backup, before anything is brought back."""
    to = _place(to)
    if not os.path.isdir(os.path.join(to, "libraries")):
        raise store.Problem("There is no backup of this app in that folder.")
    z = _zips(to)
    return {"missing": len(_missing(to)), "settings": ZIP.fullmatch(z[0])[1] if z else ""}


def _unpack(z, to):
    """The prompts, sheets and settings of a backup. The folders that are used on this computer stay the same."""
    now = store.settings()
    with store.lock, zipfile.ZipFile(z) as f:
        for x in f.namelist():
            top, _, rest = x.partition("/")
            root = {"prompts": now["prompts"], "data": store.DATA}.get(top)
            if root and rest and not x.endswith("/"):
                p = store.within(root, rest)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with f.open(x) as a, open(p + ".part", "wb") as b:
                    shutil.copyfileobj(a, b)
                os.replace(p + ".part", p)
        got = store.read_json(os.path.join(store.DATA, "settings.json"), {})
        rows = []
        for x in got.get("libraries") or []:  # a library whose folder is not here gets one inside the app
            rows.append(x if os.path.isdir(x["path"]) or not os.path.isdir(os.path.join(to, "libraries", x["name"])) else {**x, "path": os.path.join(store.HOME, "libraries", x["name"])})
        store.save_settings(**{k: now[k] for k in ("library", "prompts", "wallpapers", "model_folders")}, **({"libraries": rows} if rows else {}))


def bring_back(to, small=False):
    """Copies back the pictures that are missing here. Nothing in the library is overwritten. small: also the prompts, sheets and settings; those that are here now are kept in a zip file first."""
    def run():
        place = _place(to)
        z = _zips(place)
        if small and z:
            mine = os.path.join(store.DATA, "before_backup")
            os.makedirs(mine, exist_ok=True)
            _pack(os.path.join(mine, time.strftime("%Y%m%d_%H%M%S") + ".zip"))
            _unpack(os.path.join(place, z[0]), place)
        todo = _missing(place)
        _copy_all(todo, store.HOME)
        return f"{len(todo)} files are back." + (" Close the app and start it again to use the settings." if small and z else "")
    _work(run)


# ---------------------------------------------------------------- what takes up space
FIXED = ("diffusion_models", "text_encoders", "vae", "clip_vision", "controlnet", "ipadapter", "LLM", "RMBG")  # here the app knows which files it needs. Checkpoints, LoRAs and detectors are the choice of the person
MODEL = (".safetensors", ".pth", ".pt", ".bin", ".gguf", ".ckpt", ".onnx", ".part")


def _models():
    return os.path.join(store.ENGINE, "models")


def _unused_models():
    """Model files in the folders above that the app does not use."""
    import parts
    if parts.NOW["busy"]:
        return
    used = {os.path.normcase(os.path.join(_models(), *x.split("/"))) for x in (f["to"] for p in parts.LIST for f in p["files"])}
    for k in FIXED:
        for d, _, fs in os.walk(os.path.join(_models(), k)):
            for f in fs:
                p = os.path.join(d, f)
                if f.endswith(MODEL) and os.path.normcase(p) not in used and os.path.getsize(p) > 1024 ** 2:
                    yield p


def _row(i, name, about, paths, clear="", warn=""):
    """clear: the text of the button. '': only shown."""
    s = [size_of(p) for p in paths if os.path.exists(p)]
    return {"id": i, "name": name, "about": about, "size": sum(a for a, _ in s), "files": sum(b for _, b in s), "clear": clear, "warn": warn}


def storage():
    s, d, home = store.settings(), store.DATA, store.HOME
    rows = [_row("library", "Libraries", "Your pictures and animations, in all libraries", [x["path"] for x in store.libraries()]),
            _row("models", "Models", "What draws and animates. Advanced has a button to add more", [_models()]),
            _row("wallpapers", "Wallpapers", "The wallpapers you saved", [s["wallpapers"]]),
            _row("exports", "Exported files", "Copies you made for other programs. You can delete them in Windows", [store.EXPORTS, os.path.join(home, "Exported characters")]),
            _row("drafts", "New pictures in Create", "What you did not save yet. Save or discard it in Create", [os.path.join(d, "drafts")]),
            _row("strips", "Animation previews", "The app makes them again when an animation plays", [os.path.join(d, "strips")], "Clear"),
            _row("removed", "Removed pictures", "Pictures, sheets and poses you removed from the library that is open", [store.own("removed")], "Delete for good", "Everything you removed from this library is deleted: pictures, animations, sheets and poses. This can't be undone."),
            _row("versions", "Older versions of the app", "Kept when the app updates itself", [os.path.join(d, "old_versions")], "Clear", "You can't go back to an older version after this.")]
    for p in _unused_models():
        size, shared = os.path.getsize(p), os.stat(p).st_nlink > 1
        if shared:  # another folder on this computer holds it too, so deleting it frees nothing
            continue
        rows.append({"id": "model:" + os.path.relpath(p, _models()).replace(os.sep, "/"), "name": os.path.basename(p), "about": "A model this app does not use", "size": size, "files": 1, "clear": "Delete",
                     "warn": "This app does not use this file. If you put it there for something else, keep it. This can't be undone."})
    free = shutil.disk_usage(home)
    return {"rows": [x for x in rows if x["files"]], "free": free.free, "total": free.total}


def clear(i):
    """Empties one of the rows of storage(). Nothing else can be cleared from here. -> bytes"""
    if i.startswith("model:"):
        p = next((p for p in _unused_models() if os.path.relpath(p, _models()).replace(os.sep, "/") == i[6:]), None)
        if not p:
            raise store.Problem("That file is not there any more, or the app uses it.")
        n = size_of(p)[0]
        os.remove(p)
        return n
    top = {"strips": os.path.join(store.DATA, "strips"), "removed": store.own("removed"), "versions": os.path.join(store.DATA, "old_versions")}.get(i)
    if not top:
        raise store.Problem("This can't be cleared here.")
    n = size_of(top)[0]
    for x in os.listdir(top) if os.path.isdir(top) else []:
        p = os.path.join(top, x)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        else:
            os.remove(p)
    return n
