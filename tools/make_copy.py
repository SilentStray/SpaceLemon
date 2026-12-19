"""Makes a clean copy of the app for another computer, or for somebody else. It starts with the setup screen.
It has no model files (the app gets those), and nothing of yours: no library, wallpapers, sheets, settings, drafts or logs.

  engine\\python\\python.exe tools\\make_copy.py "D:\\SpaceLemon Studio"                 with your prompt lists (characters, themes, outfits)
  engine\\python\\python.exe tools\\make_copy.py "D:\\SpaceLemon Studio" --no-prompts    without them: the copy starts with no themes
"""
import os
import shutil
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {"__pycache__", ".git", ".cache", "input", "output", "temp", "user"}


def tree(a, b, put, skip=SKIP):
    for d, dirs, files in os.walk(a):
        dirs[:] = [x for x in dirs if x not in skip]
        for f in files:
            if not f.endswith((".pyc", ".part", ".tmp")):
                end = os.path.join(b, os.path.relpath(os.path.join(d, f), a))
                os.makedirs(os.path.dirname(end), exist_ok=True)
                put(os.path.join(d, f), end)


def link(a, b):
    try:
        os.link(a, b)
    except OSError:
        shutil.copy2(a, b)


def main():
    words = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(words) != 1:
        sys.exit(__doc__)
    out, put = os.path.abspath(words[0]), link if "--link" in sys.argv else shutil.copy2  # --link: for a quick try on the same drive
    if os.path.exists(out) and os.listdir(out):
        sys.exit("That folder is not empty. Choose a new one.")
    if (out + os.sep).startswith(HOME + os.sep):
        sys.exit("Choose a folder outside the app.")
    os.makedirs(out, exist_ok=True)
    for f in ("SpaceLemon Studio.exe", "README.txt"):
        put(os.path.join(HOME, f), os.path.join(out, f))
    for d in ("app", "tools", *([] if "--no-prompts" in sys.argv else ["prompts"])):
        tree(os.path.join(HOME, d), os.path.join(out, d), put)
    tree(os.path.join(HOME, "engine", "python"), os.path.join(out, "engine", "python"), put, {"__pycache__"})
    e, to = os.path.join(HOME, "engine", "ComfyUI"), os.path.join(out, "engine", "ComfyUI")
    for x in os.scandir(e):
        if x.is_file():
            os.makedirs(to, exist_ok=True)
            put(x.path, os.path.join(to, x.name))
        elif x.name not in SKIP | {"models"}:
            tree(x.path, os.path.join(to, x.name), put, {"__pycache__", ".git"})
    small = os.path.join("models", "vae_approx", "taesdxl_decoder.safetensors")  # for the live preview, 2 MB
    os.makedirs(os.path.dirname(os.path.join(to, small)), exist_ok=True)
    put(os.path.join(e, small), os.path.join(to, small))
    print("Ready:", out)


if __name__ == "__main__":
    main()
