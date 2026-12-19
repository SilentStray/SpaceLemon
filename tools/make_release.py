"""Copies what belongs in a release to a folder: the app, the prompts, the example library and the guide. Not the engine and the models."""
import os
import shutil
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.abspath(sys.argv[1])
if os.path.exists(out) and os.listdir(out):
    sys.exit("That folder is not empty.")
os.makedirs(out, exist_ok=True)
for f in ("SpaceLemon Studio.exe", "README.txt", "VERSION"):
    shutil.copy2(os.path.join(HOME, f), out)
for d in ("app", "prompts", os.path.join("libraries", "Example")):
    shutil.copytree(os.path.join(HOME, d), os.path.join(out, d), ignore=shutil.ignore_patterns("__pycache__", "ui"))
print(sum(len(f) for _, _, f in os.walk(out)), "files in", out)
