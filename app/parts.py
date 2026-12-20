"""The model files the app needs: what they are for, where they come from, and getting them here.
Nothing is downloaded before the person has agreed to it in the window. A file only gets its name when its checksum is right."""
import hashlib
import json
import os
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import face
import store

TRY = os.environ.get("STUDIO_PARTS")  # another list, only for trying things out
LIST = store.read_json(TRY or os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts.json"), [])
ROOT = os.path.join(store.ENGINE, "models")
HOSTS = {"huggingface.co", "civitai.com"}
KEEP_FREE = 3_000_000_000
NOW = {"busy": False, "what": "", "file": "", "done": 0, "total": 0, "speed": 0, "error": "", "note": "", "parts": []}
_stop, _lock = threading.Event(), threading.Lock()


def path(f):
    p = os.path.abspath(os.path.join(ROOT, *f["to"].split("/")))
    if not p.startswith(os.path.abspath(ROOT) + os.sep):
        raise store.Problem("This file would end up outside the folder of the models.")
    return p


def folders():
    """The engine only looks in folders that are there when it starts."""
    for d in {os.path.dirname(path(f)) for p in LIST for f in p["files"]} | {os.path.join(ROOT, "loras"), os.path.join(ROOT, "ultralytics", "segm")}:
        os.makedirs(d, exist_ok=True)


def here(f):
    return os.path.isfile(path(f)) and os.path.getsize(path(f)) > 0


def _part(p):
    files, usable = [], p["id"] == "model" and store.usable()
    for f in p["files"]:
        have = here(f)
        half = path(f) + ".part"
        files.append({"name": f["to"].split("/")[-1], "folder": os.path.dirname(path(f)), "to": f["to"], "url": f["url"], "page": f["page"], "licence": f["licence"], "size": f["size"],
                      "here": have, "half": os.path.getsize(half) if not have and os.path.isfile(half) else 0, "odd": have and os.path.getsize(path(f)) != f["size"]})
    return {**{k: p[k] for k in ("id", "name", "need", "about")}, "files": files, "here": all(x["here"] for x in files) or bool(usable), "own": usable if usable and usable != store.DEFAULT_MODEL and not all(x["here"] for x in files) else ""}


_card = None


def card():
    """Name and memory of the graphics card, or ''."""
    global _card
    if _card is None:
        try:
            got = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
            rows = [x.rsplit(",", 1) for x in got.strip().splitlines() if "," in x]
            _card = {"name": rows[0][0].strip(), "gb": round(int(rows[0][1]) / 1024)} if rows else {"name": "", "gb": 0}
        except (OSError, ValueError, subprocess.SubprocessError):
            _card = {"name": "", "gb": 0}
    return _card


def state():
    rows = [_part(p) for p in LIST]
    return {"parts": rows, "ready": all(p["here"] for p in rows if p["need"] == "needed"), "free": shutil.disk_usage(store.HOME).free, "card": card(), "root": ROOT, "now": dict(NOW)}


def need():
    """Says in plain words what has to be there before anything can be drawn."""
    gone = [p["name"] for p in (_part(x) for x in LIST if x["need"] == "needed") if not p["here"]]
    if gone:
        raise store.Problem(f"Some model files are missing: {', '.join(gone)}. Open Advanced and press Set up models.")


# ---------------------------------------------------------------- downloading
def _allowed(url):
    u = urllib.parse.urlsplit(url)
    return (u.scheme == "https" and u.hostname in HOSTS) or (bool(TRY) and u.hostname == "127.0.0.1")


class _Safe(urllib.request.HTTPRedirectHandler):
    """The two sites send large files from their own storage. That may be another address, but never an unprotected one."""
    def redirect_request(self, req, fp, code, msg, headers, new):
        if urllib.parse.urlsplit(new).scheme != "https" and not TRY:
            raise store.Problem("The site pointed to an address that is not protected. The download was stopped.")
        return super().redirect_request(req, fp, code, msg, headers, new)


def _sum(p, step=lambda n: None):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 22):
            if _stop.is_set():
                raise InterruptedError
            h.update(b)
            step(len(b))
    return h.hexdigest()


def _fetch(f, before):
    """One file, from where it stopped last time. before: bytes of the files that are ready."""
    end = path(f)
    half = end + ".part"
    os.makedirs(os.path.dirname(end), exist_ok=True)
    site = urllib.parse.urlsplit(f["page"]).hostname
    opener = urllib.request.build_opener(_Safe(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    fails = 0
    while True:
        at = began = os.path.getsize(half) if os.path.isfile(half) else 0
        if at > f["size"]:
            os.remove(half)
            fails += 1
            if fails > 2:
                raise store.Problem(f"{site} sent another file than expected. Look on its page, or download it yourself.")
            continue
        if at == f["size"]:
            break
        try:
            q = urllib.request.Request(f["url"], headers={"User-Agent": "SpaceLemonStudio", **({"Range": f"bytes={at}-"} if at else {})})
            with opener.open(q, timeout=40) as r:
                if "text/html" in (r.headers.get("Content-Type") or ""):
                    raise store.Problem(f"{site} asks you to sign in for this file. Download it yourself: press 'I will download them myself'.")
                if at and r.status != 206:
                    at = 0
                t, n = time.time(), 0
                with open(half, "ab" if at else "wb") as out:
                    while b := r.read(1 << 20):
                        if _stop.is_set():
                            raise InterruptedError
                        out.write(b)
                        at += len(b)
                        n += len(b)
                        NOW["done"] = before + min(at, f["size"])
                        if time.time() - t > 2:
                            NOW["speed"], t, n = n / (time.time() - t), time.time(), 0
                        if at > f["size"]:
                            break
            if at >= f["size"]:
                continue
            raise OSError("the connection ended early")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise store.Problem(f"{site} asks you to sign in for this file. Download it yourself: press 'I will download them myself'.") from None
            if e.code in (404, 410):
                raise store.Problem(f"{f['to'].split('/')[-1]} is no longer at {site}. Look on its page for a new address.") from None
            fails += 1
            why = f"{site} answered with error {e.code}"
        except OSError as e:
            if isinstance(e, InterruptedError):
                raise
            if getattr(e, "errno", None) == 28:
                raise store.Problem("The disk is full. Make room, then press Download again. It continues where it stopped.") from None
            fails = 1 if at - began > 1 << 22 else fails + 1  # some of it came: that is not a dead line
            why = f"there is no connection with {site}"
        if fails > 5:
            raise store.Problem(f"The download stopped: {why}. Press Download to continue where it stopped.")
        if _stop.wait(min(20, 2 ** fails)):
            raise InterruptedError
    NOW["what"] = "Checking"
    if _sum(half) != f["sha256"]:
        os.remove(half)
        raise store.Problem(f"{f['to'].split('/')[-1]} is not the file it should be, so it was not used. Try again, or download it yourself.")
    os.replace(half, end)


def _begin(what, work, *a):
    with _lock:
        if NOW["busy"]:
            raise store.Problem("Wait until the files that are on their way are here, or press Pause.")
        _stop.clear()
        NOW.update(busy=True, what=what, file="", done=0, total=0, speed=0, error="", note="", parts=[])

    def run():
        try:
            work(*a)
        except InterruptedError:
            NOW["note"] = "Paused. Press Download to continue where it stopped."
        except store.Problem as e:
            NOW["error"] = str(e)
        except Exception as e:  # shown in the window, it must never hang there
            NOW["error"] = f"{type(e).__name__}: {e}"
        finally:
            NOW.update(busy=False, speed=0)
    threading.Thread(target=run, daemon=True).start()


def download(ids, agreed):
    if agreed is not True:
        raise store.Problem("Nothing is downloaded before you agree.")
    rows = [p for p in LIST if p["id"] in set(ids or [])]
    todo = list({f["to"]: f for p in rows for f in p["files"] if not here(f)}.values())  # two parts can share a file
    if not todo:
        raise store.Problem("Tick what you want to download.")
    if not all(_allowed(f["url"]) for f in todo):
        raise store.Problem("This address is not on the list of sites the app may use.")
    total = sum(f["size"] for f in todo)
    left = total - sum(os.path.getsize(path(f) + ".part") for f in todo if os.path.isfile(path(f) + ".part"))
    free = shutil.disk_usage(store.HOME).free
    if left + KEEP_FREE > free:
        raise store.Problem(f"There is not enough room: {left / 1e9:.1f} GB is needed and {free / 1e9:.1f} GB is free. Choose less, or make room first.")

    def work():
        NOW.update(total=total, parts=[p["id"] for p in rows])
        before = 0
        for f in todo:
            NOW.update(what="Downloading", file=f["to"].split("/")[-1], done=before)
            _fetch(f, before)
            before += f["size"]
        NOW.update(done=total, note="Everything you chose is here.")
    _begin("Downloading", work)


def pause():
    _stop.set()


# ---------------------------------------------------------------- files the person already has
def _bring(src, end):
    """Shares the file when both are on the same drive, so that it takes no extra room. Otherwise it is copied."""
    os.makedirs(os.path.dirname(end), exist_ok=True)
    try:
        os.link(src, end)
        return
    except FileExistsError:
        return
    except OSError:
        pass
    if os.path.getsize(src) + KEEP_FREE > shutil.disk_usage(ROOT).free:
        raise store.Problem(f"There is not enough room to copy {os.path.basename(src)}.")
    tmp = end + ".part"
    with open(src, "rb") as a, open(tmp, "wb") as b:
        while x := a.read(1 << 22):
            if _stop.is_set():
                b.close()
                os.remove(tmp)
                raise InterruptedError
            b.write(x)
    os.replace(tmp, end)


def adopt(where):
    """where: a file, or a folder such as that of a ComfyUI. Files are known by their checksum, so their names do not matter."""
    where = os.path.abspath(str(where or ""))
    if not os.path.exists(where) or os.path.dirname(where) == where:
        raise store.Problem("Choose a file, or the folder with the models. Not a whole drive.")

    def work():
        want = list({f["to"]: f for p in LIST for f in p["files"] if not here(f)}.values())
        sizes = {}
        for f in want:
            sizes.setdefault(f["size"], []).append(f)
        every = [where] if os.path.isfile(where) else [os.path.join(d, x) for d, _, fs in os.walk(where) for x in fs]
        mine, hits, small = os.path.abspath(ROOT) + os.sep, [], 1 << 16
        for p in every:
            try:
                n = os.path.getsize(p)
            except OSError:
                continue
            if n in sizes and not p.endswith(".part") and not p.startswith(mine):
                hits.append((n, p))
        hits.sort(key=lambda x: -sum(os.path.basename(x[1]).lower() == f["to"].split("/")[-1].lower() for f in sizes[x[0]]))  # the likely ones first
        NOW.update(total=sum(n for n, _ in hits), what="Looking at")
        found = 0
        for n, p in hits:
            open_ = [f for f in sizes[n] if not here(f)]
            if open_:
                NOW["file"], at = os.path.basename(p), NOW["done"]
                s = _sum(p, lambda k: NOW.__setitem__("done", NOW["done"] + k)) if n > small else _sum(p)
                NOW["done"] = at + n
                for f in open_:
                    if f["sha256"] == s:
                        _bring(p, path(f))
                        found += 1
            else:
                NOW["done"] += n
        say = [f"{found} file{'' if found == 1 else 's'} added." if found else ""]
        if os.path.isfile(where) and not found:
            if any(store.same_file(where, path(f)) for p in LIST for f in p["files"] if here(f)):
                say = ["This file was already here."]
            elif where.lower().endswith(".safetensors") and face.fits(where):
                end = os.path.join(ROOT, "checkpoints", os.path.basename(where))
                if not os.path.exists(end):
                    _bring(where, end)
                store.save_settings(own_model=os.path.basename(where))
                say = [f"{os.path.splitext(os.path.basename(where))[0]} is now the model that draws. The app is designed for the WAI model, so pictures can look different."]
            else:
                raise store.Problem("This is not one of the files on the list, and not an Illustrious or SDXL model either.")
        elif os.path.isdir(where):
            deep = [d for d in (os.path.join(where, "checkpoints"), os.path.join(where, "models", "checkpoints"), os.path.join(where, "ComfyUI", "models", "checkpoints")) if os.path.isdir(d)]
            old = store.settings()["model_folders"]
            new = [d for d in deep if not any(os.path.normcase(d) == os.path.normcase(x) for x in old) and not (d + os.sep).startswith(mine)
                   and any(x.lower().endswith(".safetensors") and face.fits(os.path.join(r, x)) for r, _, fs in os.walk(d) for x in fs)]
            if new:
                store.save_settings(model_folders=[*old, *new])
                say.append("The models and LoRAs in that folder can be chosen in Advanced after you restart the app.")
            if not found and not new:
                raise store.Problem("None of the missing files were found in that folder.")
        NOW["note"] = " ".join(x for x in say if x)
    _begin("Looking", work)
