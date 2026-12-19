"""Puts the drawing engine together from public sources: Python, its packages, ComfyUI and the add-ons, each at a fixed version.
The release action runs this. Needs Windows, Python 3.13 with pip, and about 12 GB of free room.

  python tools/get_engine.py <folder> [--zips <folder>] [--address <web address of the zips>]
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWN = os.path.join(HERE, "engine_parts")
PYTHON = "https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip"
TORCH = "https://download.pytorch.org/whl/cu130"
# Microsoft's C++ runtime files. Not every Windows has them, and PyTorch does not start without them
RUNTIME = ("https://files.pythonhosted.org/packages/c2/6e/7ba5696e9d8c1bcb01352f06e441497c308e84f75aba598400646ab31ca7/msvc_runtime-14.51.36231-cp313-cp313-win_amd64.whl",
           "f3c3ac4f733a774f6ae209567e533bfde6f72dc1c10977733bfe09ce01e5b624")
SOURCES = {  # folder in the engine: (GitHub project, commit, what to leave out)
    "": ("Comfy-Org/ComfyUI", "65787d668397d230bf5839d69a0a7239e2dad378", None),
    "ComfyUI_IPAdapter_plus": ("cubiq/ComfyUI_IPAdapter_plus", "a0f451a5113cf9becb0847b92884cb10cbdec0ef", r"^(examples|\.github)(/|$)"),
    "comfyui-impact-pack": ("ltdrdata/ComfyUI-Impact-Pack", "ad44765f91c158c6a721e0871c8c5f6ad499b0a2", r"^(docs|example_workflows|notebook|tests|troubleshooting|wildcards|js|\.github)(/|$)"),
    "comfyui-impact-subpack": ("ltdrdata/ComfyUI-Impact-Subpack", "50c7b71a6a224734cc9b21963c6d1926816a97f1", r"^\.github(/|$)"),
    "comfyui-florence2": ("kijai/ComfyUI-Florence2", "9ece3de914214c5f581d725167bc9d0eeb0d1120", r"^\.github(/|$)"),
}
KEEP = r"^(comfy|comfy_extras|comfy_api|comfy_execution|comfy_config|app|alembic_db|utils|middleware|api_server)/|^[^/]+\.(py|toml|ini)$|^(LICENSE|requirements\.txt)$"
SPARE = re.compile(r"^torch/(include|share|test)/|^[^/]+/tests?/|/__pycache__/|\.pdb$|\.pyc$|^bin/")
PART = 1_700_000_000  # GitHub takes files up to 2 GB


def web(url):
    print("from", url, flush=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SpaceLemonStudio"}), timeout=120) as r:
        return r.read()


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def sources(comfy):
    for name, (project, commit, skip) in SOURCES.items():
        with zipfile.ZipFile(io.BytesIO(web(f"https://codeload.github.com/{project}/zip/{commit}"))) as z:
            for i in z.infolist():
                rel = i.filename.split("/", 1)[1]
                if i.is_dir() or not rel or (not re.search(KEEP, rel) or rel.endswith("nodes_glsl.py") if not name else re.search(skip, rel)):
                    continue
                put(os.path.join(comfy, *(["custom_nodes", name] if name else []), *rel.split("/")), z.read(i))
    shutil.copytree(os.path.join(OWN, "nodes"), os.path.join(comfy, "custom_nodes"), dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    put(os.path.join(comfy, "models", "vae_approx", "taesdxl_decoder.safetensors"), open(os.path.join(OWN, "taesdxl_decoder.safetensors"), "rb").read())
    put(os.path.join(comfy, "web_none", "index.html"), b"SpaceLemon Studio engine")


def runtime(to):
    """Next to python.exe, where Windows looks first."""
    data = web(RUNTIME[0])
    if hashlib.sha256(data).hexdigest() != RUNTIME[1]:
        sys.exit("The C++ runtime files are not the expected ones.")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if "/data/Scripts/" in n and n.endswith(".dll"):
                put(os.path.join(to, os.path.basename(n)), z.read(n))


def python(to):
    with zipfile.ZipFile(io.BytesIO(web(PYTHON))) as z:
        z.extractall(to)
    runtime(to)
    put(os.path.join(to, "python313._pth"), b"../ComfyUI\npython313.zip\n.\nLib/site-packages\nimport site\n")
    site = os.path.join(to, "Lib", "site-packages")
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-compile", "--no-cache-dir", "--disable-pip-version-check", "--extra-index-url", TORCH,
                    "--target", site, "-r", os.path.join(OWN, "requirements.txt")], check=True)
    for d, _, files in os.walk(site):
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), site).replace("\\", "/")
            if (SPARE.search(rel) and not rel.startswith("torch/testing/")) or (rel.endswith(".lib") and not rel.startswith("triton")):
                os.remove(os.path.join(d, f))
    for d in ("Include", "libs"):  # the speed-up library (triton) builds small parts with these
        shutil.copytree(os.path.join(sys.base_prefix, d), os.path.join(to, d), dirs_exist_ok=True)


def version():
    """Changes when anything the engine is made of changes."""
    h = hashlib.sha256(b"2")  # a new number gives the same engine a new release
    for d, dirs, files in os.walk(OWN):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(files):
            h.update(f.encode() + open(os.path.join(d, f), "rb").read().replace(b"\r\n", b"\n"))
    h.update(json.dumps([PYTHON, RUNTIME, TORCH, SOURCES]).encode())
    return h.hexdigest()[:12]


def zips(engine, to, address):
    """Parts that are each complete zip files. Names inside start at the folder of the app."""
    os.makedirs(to, exist_ok=True)
    made, z, v = [], None, version()
    put(os.path.join(engine, "version.txt"), v.encode())
    every = [os.path.join(d, f) for d, _, fs in os.walk(engine) for f in fs]
    last = os.path.join(engine, "python", "pythonw.exe")  # when this is there, all of it is
    for p in [x for x in every if x != last] + [last]:
        if z is None or z.fp.tell() > PART - 700_000_000 and os.path.getsize(p) > 400_000_000 or z.fp.tell() > PART:
            if z:
                z.close()
            made.append(os.path.join(to, f"engine-{len(made) + 1}.zip"))
            z = zipfile.ZipFile(made[-1], "w", zipfile.ZIP_DEFLATED, compresslevel=6)
        z.write(p, "engine/" + os.path.relpath(p, engine).replace("\\", "/"))
    z.close()
    rows = []
    for p in made:
        n = os.path.getsize(p)
        if n >= 2_000_000_000:
            sys.exit(f"{p} is too large for a release: {n}")
        with open(p, "rb") as f:
            rows.append({"url": f"{address}/{os.path.basename(p)}", "size": n, "sha256": hashlib.file_digest(f, "sha256").hexdigest()})
    room = sum(os.path.getsize(p) for p in every)
    put(os.path.join(to, "engine.json"), json.dumps({"version": v, "page": address.replace("/download/", "/tag/"), "room": room, "files": rows}, indent=1).encode())
    print("parts:", [(os.path.basename(r["url"]), r["size"]) for r in rows], "unpacked:", room)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", nargs="?")
    a.add_argument("--zips")
    a.add_argument("--address", default="")
    a.add_argument("--version", action="store_true", help="only say which version this would be")
    a.add_argument("--pack-only", action="store_true", help="only make the zips of an engine that is there")
    a.add_argument("--code-only", action="store_true", help="without Python and its packages, to look at the rest")
    o = a.parse_args()
    if o.version:
        print(version())
        sys.exit()
    if not o.folder:
        a.error("a folder is needed")
    if not o.pack_only:
        sources(os.path.join(o.folder, "ComfyUI"))
    if not o.code_only and not o.pack_only:
        python(os.path.join(o.folder, "python"))
    if o.zips:
        zips(os.path.abspath(o.folder), os.path.abspath(o.zips), o.address)
