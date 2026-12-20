"""New versions of the app: looks on GitHub, and puts a newer version in place when the person says so."""
import hashlib
import json
import os
import re
import shutil
import time
import urllib.request
import zipfile

import store

TRY = os.environ.get("STUDIO_RELEASES")  # another address, only for trying things out
NEWEST = TRY or "https://api.github.com/repos/edgeofsanity76/SpaceLemon/releases/latest"
FROM = re.compile(r"https://github\.com/edgeofsanity76/SpaceLemon/releases/download/v[\d.]+/SpaceLemon-Studio-[\d.]+\.zip")
NOW = {"busy": False, "done": 0, "total": 0, "what": ""}
EXE, AWAY = "SpaceLemon Studio.exe", "SpaceLemon Studio.old.exe"


def version():
    try:
        with open(os.path.join(store.HOME, "VERSION"), encoding="utf8") as f:
            return f.read().strip()
    except OSError:
        return "0"


def number(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)) or (0,)


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SpaceLemonStudio"}), timeout=20)


def allowed(url):
    """Only the releases of this app."""
    return bool(FROM.fullmatch(url)) or bool(TRY) and url.startswith("http://127.0.0.1:")


def newest():
    """The newest version on GitHub. Nothing about this computer or its pictures is sent."""
    try:
        with _open(NEWEST) as r:
            a = json.load(r)
    except (OSError, ValueError):
        raise store.Problem("GitHub could not be reached. Try again later.") from None
    v = str(a.get("tag_name") or "").lstrip("v")
    f = next((x for x in a.get("assets") or [] if allowed(str(x.get("browser_download_url")))), {})
    good = re.fullmatch(r"sha256:([0-9a-f]{64})", str(f.get("digest")))
    return {"now": version(), "version": v, "new": bool(good) and number(v) > number(version()), "notes": str(a.get("body") or ""), "size": f.get("size") or 0, "url": f.get("browser_download_url") or "", "sum": good[1] if good else ""}


def update():
    """Downloads the newest version, checks it, keeps the old app, and puts the new files in their place. Pictures and settings are not touched."""
    if NOW["busy"]:
        raise store.Problem("The update is already on its way.")
    NOW.update(busy=True, done=0, total=0, what="Looking for the newest version")
    place = os.path.join(store.DATA, "update")
    try:
        new = newest()
        if not new["new"]:
            raise store.Problem("You have the newest version.")
        shutil.rmtree(place, ignore_errors=True)
        os.makedirs(place)
        z, h = os.path.join(place, "new.zip"), hashlib.sha256()
        NOW.update(what="Downloading", total=new["size"])
        try:
            with _open(new["url"]) as r, open(z, "wb") as f:
                while part := r.read(1 << 18):
                    f.write(part)
                    h.update(part)
                    NOW["done"] += len(part)
        except OSError:
            raise store.Problem("The download stopped. Nothing was changed. Try again.") from None
        if h.hexdigest() != new["sum"]:
            raise store.Problem("The file that was downloaded is damaged. Nothing was changed. Try again.")
        NOW["what"] = "Putting it in place"
        files = os.path.join(place, "files")
        try:
            with zipfile.ZipFile(z) as f:
                for x in f.namelist():
                    store.within(files, x)  # nothing may land outside
                f.extractall(files)
        except zipfile.BadZipFile:
            raise store.Problem("The file that was downloaded is damaged. Nothing was changed. Try again.") from None
        top = next((d for d, _, fs in os.walk(files) if EXE in fs and os.path.isfile(os.path.join(d, "app", "main.py"))), None)
        if not top:
            raise store.Problem("The new version is not complete. Nothing was changed.")
        install(top)
        return new["version"]
    finally:
        NOW["busy"] = False
        shutil.rmtree(place, ignore_errors=True)


def _lay(src, home):
    """Puts the files of a version over those of the app. Windows does not let a program that runs be replaced, but it can get another name."""
    for x in ("app", "README.txt", "VERSION"):
        a = os.path.join(src, x)
        if os.path.isdir(a):
            shutil.copytree(a, os.path.join(home, x), dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.isfile(a):
            shutil.copy2(a, home)
    exe, away = os.path.join(home, EXE), os.path.join(home, AWAY)
    if os.path.isfile(exe):
        os.rename(exe, away)
    shutil.copy2(os.path.join(src, EXE), exe)


def install(top):
    """top: the folder with the new version. When something goes wrong the old files are put back."""
    home = store.HOME
    tidy()
    if os.path.exists(os.path.join(home, AWAY)):
        raise store.Problem("An older window of the app is still open. Close it and try again.")
    old = os.path.join(store.DATA, "old_versions", f"{version()} {time.strftime('%Y-%m-%d %H%M%S')}")
    shutil.copytree(os.path.join(home, "app"), os.path.join(old, "app"), ignore=shutil.ignore_patterns("__pycache__"))
    for x in ("README.txt", "VERSION", EXE):
        if os.path.isfile(os.path.join(home, x)):
            shutil.copy2(os.path.join(home, x), old)
    try:
        _lay(top, home)
        app = os.path.join(home, "app")
        for d, _, fs in os.walk(app):  # parts of the program that the new version does not have
            rel = os.path.relpath(d, app)
            for f in fs:
                if f.endswith(".py") and not os.path.isfile(os.path.join(top, "app", rel, f)):
                    os.remove(os.path.join(d, f))
        prompts = os.path.join(top, "prompts")
        for d, _, fs in os.walk(prompts):  # only lists that are not there yet: the person may have changed theirs
            for f in fs:
                p = os.path.join(store.settings()["prompts"], os.path.relpath(os.path.join(d, f), prompts))
                if not os.path.exists(p):
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    shutil.copy2(os.path.join(d, f), p)
    except OSError as e:
        _back(old, home)
        raise store.Problem(f"The update could not be put in place, and the old version is back: {e.strerror or e}.") from None


def _back(old, home):
    shutil.copytree(os.path.join(old, "app"), os.path.join(home, "app"), dirs_exist_ok=True)
    for x in ("README.txt", "VERSION"):
        if os.path.isfile(os.path.join(old, x)):
            shutil.copy2(os.path.join(old, x), home)
    exe, away = os.path.join(home, EXE), os.path.join(home, AWAY)
    if os.path.isfile(away):  # the old program still runs under its other name
        if os.path.isfile(exe):
            os.remove(exe)
        os.rename(away, exe)


def tidy():
    """After an update the old program can go. It is still in old_versions."""
    try:
        os.remove(os.path.join(store.HOME, AWAY))
    except OSError:
        pass
