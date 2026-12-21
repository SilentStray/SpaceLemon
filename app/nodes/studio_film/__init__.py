"""The app's own steps for animations: a close-up of the face, and the finished drawings. They belong to the app, not to the engine that is downloaded once."""
import importlib
import os
import shutil
import sys

import cv2
import numpy as np
import torch
from PIL import Image

import comfy.model_management as mm
import comfy.utils
import folder_paths

APP = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def own(name):
    """A part of the app."""
    if APP not in sys.path:
        sys.path.append(APP)  # last, so nothing of the engine is hidden
    return importlib.import_module(name)


def cut(rgb):
    """Takes a flat, strong colour away. rgb 0..1 -> (rgb, alpha). The same as in the engine's own step."""
    for m in [x for x in list(sys.modules.values()) if hasattr(x, "__dict__")]:
        if "StudioAnimation" in vars(m) and "cut" in vars(m):
            return m.cut(rgb)
    raise RuntimeError("The cutting step of the engine is missing.")


def enlarge(model, im):
    for m in [x for x in list(sys.modules.values()) if hasattr(x, "__dict__")]:
        if "StudioAnimation" in vars(m) and "enlarge" in vars(m):
            return m.enlarge(model, im)
    raise RuntimeError("The enlarging step of the engine is missing.")


def square(found, w, h, room=1.3):
    """One square that holds the head in every drawing, 0..1 of the page, or None. found: (x, y, side) in pixels."""
    f = np.array(found, float)
    if len(f) == 0:
        return None
    mid = np.median(f, axis=0)  # a wrong find far away does not count
    f = f[(np.abs(f[:, 2] / mid[2] - 1) < .6)]
    if len(f) == 0:
        return None
    x0, y0 = (f[:, 0] - f[:, 2] / 2).min(), (f[:, 1] - f[:, 2] / 2).min()
    x1, y1 = (f[:, 0] + f[:, 2] / 2).max(), (f[:, 1] + f[:, 2] / 2).max()
    s = min(max(x1 - x0, y1 - y0) * room, w, h)
    x, y = min(max(0, (x0 + x1 - s) / 2), w - s), min(max(0, (y0 + y1 - s) / 2), h - s)
    return float(x / w), float(y / h), float(s / w), float(s / h)


def crop(im, box, side):
    """A part of a picture (height, width, 3), as a square."""
    h, w = im.shape[:2]
    x0, y0, x1, y1 = box[0] * w, box[1] * h, (box[0] + box[2]) * w, (box[1] + box[3]) * h
    k = side / (x1 - x0)
    m = np.array([[k, 0, -x0 * k + (k - 1) / 2], [0, side / (y1 - y0), -y0 * side / (y1 - y0) + (k - 1) / 2]])
    if k < 1:
        return cv2.resize(im[round(y0):round(y1), round(x0):round(x1)], (side, side), interpolation=cv2.INTER_AREA)
    return np.clip(cv2.warpAffine(im, m, (side, side), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, 1)


def paste(page, face, box):
    """Puts the close-up back, with a soft edge, and in the colours the page has there."""
    h, w = page.shape[:2]
    x0, y0, x1, y1 = round(box[0] * w), round(box[1] * h), round((box[0] + box[2]) * w), round((box[1] + box[3]) * h)
    new = np.clip(cv2.resize(face, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA if face.shape[1] > x1 - x0 else cv2.INTER_CUBIC), 0, 1)
    old = page[y0:y1, x0:x1]
    # the colours of the figure only: the strong colour behind would bleed into the hair
    back = np.median(np.concatenate([page[:6].reshape(-1, 3), page[:, :6].reshape(-1, 3), page[:, -6:].reshape(-1, 3)]), axis=0)
    both = ((np.linalg.norm(old - back, axis=2) > .38) & (np.linalg.norm(new - back, axis=2) > .38)).astype(np.float32)
    both = cv2.erode(both, np.ones((5, 5), np.uint8))[..., None]
    soft = lambda a: cv2.GaussianBlur(a, (0, 0), max(2, (x1 - x0) * .12)).reshape(a.shape[:2] + (-1,))
    shift = np.clip(soft((old - new) * both) / np.maximum(soft(both), .02), -.06, .06)
    new = np.where(np.linalg.norm(new - back, axis=2)[..., None] > .25, np.clip(new + shift, 0, 1), new)
    ramp = lambda n, lo, hi: np.minimum(1 if lo else np.clip((np.arange(n) + .5) / (n * .14), 0, 1), 1 if hi else np.clip((n - np.arange(n) - .5) / (n * .14), 0, 1)) * np.ones(n)
    a = (ramp(y1 - y0, y0 <= 0, y1 >= h)[:, None] * ramp(x1 - x0, x0 <= 0, x1 >= w)[None])[..., None].astype(np.float32)
    a = a * a * (3 - 2 * a)
    out = page.copy()
    out[y0:y1, x0:x1] = old * (1 - a) + new * a
    return out


def lab(rgb):
    return cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2LAB)


def steps(x):
    """The place of a colour in the table: lightness in 8 steps, a and b in 64."""
    return (np.clip(x[..., 0] * .08, 0, 7.99).astype(int), np.clip((x[..., 1] + 128) / 4, 0, 63).astype(int), np.clip((x[..., 2] + 128) / 4, 0, 63).astype(int))


def palette(rgb, a):
    """The colours the character really has, from the first drawing. -> for every colour: how far the nearest one is, and which"""
    p = lab(rgb)[a > .95]
    n = np.zeros((8, 64, 64), np.float32)
    np.add.at(n, steps(p), 1)
    have, far, to = n > max(20, len(p) * .0004), [], []
    if not have.any():
        return None
    for i in range(8):
        h = have[max(0, i - 1):i + 2].any(0)
        h = h if h.any() else have.any(0)
        d, label = cv2.distanceTransformWithLabels((~h).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        t, (ys, xs) = np.zeros((label.max() + 1, 2), np.float32), np.nonzero(h)
        t[label[ys, xs]] = np.stack([ys, xs], 1) * 4 - 126
        far.append(d * 4)
        to.append(t[label])
    return np.stack(far), np.stack(to)


def true_colours(rgb, a, known, box):
    """Fast hands and hair pick up a tint from the strong colour behind. Colours the character does not have go back to the nearest one they do.
    Not in the face: opening eyes and a mouth may show new colours."""
    x = lab(rgb)
    at, seen = steps(x), (a > .02).astype(np.float32)[..., None]
    move = (known[1][at] - x[..., 1:]) * np.clip((known[0][at] - 5) / 6, 0, 1)[..., None] * seen
    soft = lambda v: cv2.GaussianBlur(v, (0, 0), 3).reshape(v.shape[:2] + (-1,))
    move = soft(move) / np.maximum(soft(seen), .01)
    h, w = a.shape
    keep = np.ones((h, w), np.float32)
    m = .1  # the head is in the middle of the close-up, with room around it
    keep[round((box[1] + box[3] * m) * h):round((box[1] + box[3] * (1 - m)) * h), round((box[0] + box[2] * m) * w):round((box[0] + box[2] * (1 - m)) * w)] = 0
    x[..., 1:] += move * cv2.GaussianBlur(keep, (0, 0), max(2, box[2] * w * .04))[..., None]
    return np.clip(cv2.cvtColor(x, cv2.COLOR_LAB2RGB), 0, 1)


class StudioFaces:
    """Finds the head in an animation and cuts a close-up of it out of every drawing, and out of the sharp picture it began with."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "picture": ("IMAGE",), "side": ("INT", {"default": 720, "min": 64, "max": 4096})}}

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = ("IMAGE", "IMAGE", "STUDIO_BOX"), ("close", "first", "box"), "find", "studio"

    def find(self, images, picture, side):
        h, w = images.shape[1:3]
        find, found = own("heads").find, []
        for i in sorted({*range(0, len(images), 4), len(images) - 1}):
            px = (images[i].cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)
            got, sure = find(cv2.resize(px, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC))
            if got and sure > .25:
                found.append([v / 2 for v in got])
        box = square(found, w, h)
        if box is None:  # seen from behind, for example: nothing to improve. The close-up is never asked for then, see StudioFilm
            return images[:1], picture[:1], None
        close = np.stack([crop(x.cpu().numpy(), box, side) for x in images])
        return torch.from_numpy(close.astype(np.float32)), torch.from_numpy(crop(picture[0].cpu().numpy(), box, side)[None].astype(np.float32)), box


class StudioFilm:
    """Enlarges the drawings, puts the close-ups of the face back, cuts the character out and keeps everything without any loss."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "upscale_model": ("UPSCALE_MODEL",), "folder": ("STRING", {"default": ""}), "name": ("STRING", {"default": "part_1"}), "skip_last": ("BOOLEAN", {"default": False}), "every": ("INT", {"default": 1, "min": 1}), "pace": ("STRING", {"default": ""})},
                "optional": {"box": ("STUDIO_BOX",), "faces": ("IMAGE", {"lazy": True}), "begin": ("IMAGE",), "raw": ("BOOLEAN", {"default": False})}}

    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = ("IMAGE",), "save", True, "studio"

    def check_lazy_status(self, box=None, faces=None, **_):
        return ["faces"] if box is not None and faces is None else []

    def save(self, images, upscale_model, folder, name, skip_last, every, pace, box=None, faces=None, begin=None, raw=False):
        """begin: the picture for the next movement. It goes on from here, so one movement is finished before the next one starts.
        raw: keeps every drawing as the model made it, so the movement can be drawn again in a better quality."""
        to = os.path.join(folder_paths.get_output_directory(), folder, name)
        shutil.rmtree(to, ignore_errors=True)
        os.makedirs(os.path.join(to, "raw") if raw else to)
        for i, x in enumerate(images if raw else []):
            Image.fromarray((x.cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)).save(os.path.join(to, "raw", f"{i:04}.png"), compress_level=1)
        images, faces = images[::every], faces[::every] if faces is not None and box is not None else None
        if skip_last and len(images) > 2:  # the last drawing is the first one again
            images = images[:-1]
        with open(os.path.join(to, "length.txt"), "w") as f:
            f.write(str(len(images)))
        keep = own("timing").pick([(x.cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8) for x in images], pace)  # only these are worth the work
        bar = comfy.utils.ProgressBar(len(keep))
        mm.free_memory(7 * 1024 ** 3, mm.get_torch_device())  # the video model still fills the card: without room, enlarging is ten times as slow
        mm.soft_empty_cache()
        mm.load_models_gpu([upscale_model.patcher], memory_required=512 * 512 * 3 * 4 * upscale_model.scale * 384, force_full_load=True)
        h, w = images.shape[1] * 2, images.shape[2] * 2
        for done, i in enumerate(keep, 1):
            big = cv2.resize(enlarge(upscale_model, images[i]), (w, h), interpolation=cv2.INTER_AREA)
            if faces is not None and i < len(faces):
                big = paste(big, faces[i].cpu().numpy(), box)
            rgb, a = cut(big.astype(np.float32))
            if box is not None:
                known = palette(rgb, a) if done == 1 else known
                rgb = true_colours(rgb, a, known, box) if known else rgb
            Image.fromarray((np.dstack([rgb, a]) * 255).round().clip(0, 255).astype(np.uint8), "RGBA").save(os.path.join(to, f"{i:04}.png"), compress_level=1)
            bar.update_absolute(done)
        return {"ui": {"film": [name]}, "result": (begin,)}


class StudioShot:
    """The drawings of one shot of a story, enlarged, with their background."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "upscale_model": ("UPSCALE_MODEL",), "folder": ("STRING", {"default": ""}), "pace": ("STRING", {"default": ""})}}

    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = (), "save", True, "studio"

    def save(self, images, upscale_model, folder, pace):
        to = os.path.join(folder_paths.get_output_directory(), folder, "shot")
        shutil.rmtree(to, ignore_errors=True)
        os.makedirs(to)
        keep = own("timing").pick([(x.cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8) for x in images], pace)
        bar = comfy.utils.ProgressBar(len(keep))
        mm.free_memory(7 * 1024 ** 3, mm.get_torch_device())
        mm.soft_empty_cache()
        mm.load_models_gpu([upscale_model.patcher], memory_required=512 * 512 * 3 * 4 * upscale_model.scale * 384, force_full_load=True)
        h, w = images.shape[1] * 2, images.shape[2] * 2
        for done, i in enumerate(keep, 1):
            big = cv2.resize(enlarge(upscale_model, images[i]), (w, h), interpolation=cv2.INTER_AREA)
            Image.fromarray((big * 255).round().clip(0, 255).astype(np.uint8)).save(os.path.join(to, f"{i:04}.jpg"), quality=95, subsampling=0)
            bar.update_absolute(done)
        return {"ui": {"shot": [folder]}}


class StudioFollow:
    """The drawings of a smaller version, laid on the larger page: the movement to follow."""
    @classmethod
    def INPUT_TYPES(cls):
        n = ("FLOAT", {"default": 1.0, "min": -9999.0, "max": 9999.0, "step": .0001})
        return {"required": {"folder": ("STRING", {"default": ""}), "name": ("STRING", {"default": ""}), "width": ("INT", {"default": 64, "max": 4096}), "height": ("INT", {"default": 64, "max": 4096}), "length": ("INT", {"default": 5, "max": 999}), "scale": n, "x": n, "y": n}}

    RETURN_TYPES, FUNCTION, CATEGORY = ("IMAGE",), "load", "studio"

    def load(self, folder, name, width, height, length, scale, x, y):
        d = os.path.join(folder_paths.get_output_directory(), folder, name)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        if not files:
            raise RuntimeError("The drawings of the smaller version are gone. Make the animation again.")
        m, out = np.array([[scale, 0, x], [0, scale, y]], np.float64), []
        for i in range(length):
            with Image.open(os.path.join(d, files[min(i, len(files) - 1)])) as im:
                px = np.asarray(im.convert("RGB")).astype(np.float32) / 255
            out.append(np.clip(cv2.warpAffine(px, m, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, 1))
        return (torch.from_numpy(np.stack(out)),)


NODE_CLASS_MAPPINGS = {"StudioShot": StudioShot, "StudioFollow": StudioFollow, "StudioFaces": StudioFaces, "StudioFilm": StudioFilm}
