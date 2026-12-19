"""Puts the optional prompt files (18+) in one zip, which the app reads with Import prompts. Run it after changing those files."""
import os
import zipfile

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


if __name__ == "__main__":
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files().items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)
    print(ZIP, os.path.getsize(ZIP))
