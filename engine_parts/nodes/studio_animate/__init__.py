"""The last step of an animation: picks the drawings, enlarges them, takes the plain background away and saves one moving picture."""
import importlib.util
import json
import os

import cv2
import numpy as np
import torch
from PIL import Image

import comfy.model_management as mm
import comfy.utils
import folder_paths


DRAW, KEEP = 10, 1  # how long enlarging and saving one drawing take, compared with each other


def cut(rgb):
    """Takes a flat, strong colour away. rgb 0..1 -> (rgb, alpha). The rim gets the colour of the figure, so nothing of the background shines through."""
    f = rgb.astype(np.float32)
    rim = np.concatenate([f[:6].reshape(-1, 3), f[:, :6].reshape(-1, 3), f[:, -6:].reshape(-1, 3)])
    back = np.median(rim, axis=0)
    d = np.linalg.norm(f - back, axis=2)
    k = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    solid = (d > .38).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats((d > .16).astype(np.uint8), connectivity=8)
    speck = st[:, cv2.CC_STAT_AREA] < max(60, (st[1:, cv2.CC_STAT_AREA].max() if n > 1 else 0) * .0005)
    speck[0] = True  # what is this close to the background belongs to it, unless it touches the figure
    touch = cv2.dilate((~speck[lab]).astype(np.uint8), k(5)) > 0
    core = cv2.erode(solid, k(7))
    strong = np.maximum(cv2.dilate(d, k(7)), .5)
    a = np.where(core > 0, 1, np.clip((d - .1) / (strong * .8 - .1), 0, 1)).astype(np.float32)
    a[~touch] = 0
    # the rim: mix the background out, and let it lean no more towards the background's colour than the nearest sure place of the figure. Its ink lines stay
    out = f.copy()
    if core.any():
        near = cv2.distanceTransformWithLabels((core == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]
        ys, xs = np.nonzero(core)
        table = np.zeros((near.max() + 1, 3), np.float32)
        table[near[ys, xs]] = f[ys, xs]
        b = np.maximum(a, .25)[..., None]
        own = np.clip((f - (1 - b) * back) / b, 0, 1)
        lean = back - back.mean()
        lean /= np.linalg.norm(lean)
        more = np.maximum(own @ lean - np.maximum(table @ lean, 0)[near], 0)[..., None]
        out = np.where(core[..., None] > 0, f, np.clip(own - more * lean, 0, 1))
    return out, a


def enlarge(model, im):
    """One drawing, 4 times as large. Without a progress bar of its own: that one would start again for every drawing."""
    x, tile = im[None].movedim(-1, -3).to(model.patcher.load_device), 512
    half = x.device.type == "cuda"  # 2.5 times as fast, and no visible difference
    while True:
        try:
            with torch.autocast(x.device.type, dtype=torch.float16, enabled=half):
                big = comfy.utils.tiled_scale(x, lambda a: model(a.float()).float(), tile_x=tile, tile_y=tile, overlap=32, upscale_amount=model.scale, output_device="cpu")[0]
            if half and not torch.isfinite(big).all():
                half = False
                continue
            return big.movedim(0, -1).clamp(0, 1).float().numpy()
        except Exception as e:
            mm.raise_non_oom(e)
            tile //= 2
            if tile < 128:
                raise


class StudioAnimation:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "upscale_model": ("UPSCALE_MODEL",), "every": ("INT", {"default": 1, "min": 1}), "fps": ("INT", {"default": 12, "min": 1}),
                             "loop": ("BOOLEAN", {"default": True}), "folder": ("STRING", {"default": ""})}}

    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = (), "save", True, "studio"

    def save(self, images, upscale_model, every, fps, loop, folder):
        images = images[::every]
        if loop and len(images) > 2:
            images = images[:-1]  # the last drawing is the first one again
        work, spent, done = len(images) * (DRAW + KEEP), 0, []  # one bar for enlarging, cutting out and saving
        bar = comfy.utils.ProgressBar(work)
        mm.load_models_gpu([upscale_model.patcher], memory_required=512 * 512 * 3 * 4 * upscale_model.scale * 384, force_full_load=True)
        h, w = images.shape[1] * 2, images.shape[2] * 2
        for im in images:
            big = enlarge(upscale_model, im)
            rgb, a = cut(cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA))
            done.append((np.dstack([rgb, a]) * 255).round().clip(0, 255).astype(np.uint8))
            spent += DRAW
            bar.update_absolute(spent)
        seen = np.max([x[..., 3] for x in done], axis=0) > 12
        if not seen.any():
            raise ValueError("No character was found in the animation. Try again.")
        ys, xs = np.nonzero(seen.any(1))[0], np.nonzero(seen.any(0))[0]
        box = (max(0, xs[0] - 8), max(0, ys[0] - 8), min(w, xs[-1] + 9), min(h, ys[-1] + 9))
        pics = [Image.fromarray(x, "RGBA").crop(tuple(int(v) for v in box)) for x in done]

        def told(p):  # the file maker turns to every drawing once
            seek = p.seek

            def turn(i):
                nonlocal spent
                spent = min(work, spent + KEEP)
                bar.update_absolute(spent)
                seek(i)
            p.seek = turn
        for p in pics:
            told(p)
        at = [round(i * 1000 / fps) for i in range(len(pics) + 1)]
        to = os.path.join(folder_paths.get_output_directory(), folder)
        os.makedirs(to, exist_ok=True)
        name = "animation.webp"
        pics[0].save(os.path.join(to, name + ".part"), "WEBP", save_all=True, append_images=pics[1:], duration=[b - a for a, b in zip(at, at[1:])], loop=0, quality=88, alpha_quality=95, method=2)
        os.replace(os.path.join(to, name + ".part"), os.path.join(to, name))
        return {"ui": {"animation": [name]}}


NODE_CLASS_MAPPINGS = {"StudioAnimation": StudioAnimation}


class StudioPrompt:
    """Writes the prompt from what Florence saw (app/wan.py), and hands what it saw back to the app."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"words": ("STRING", {"forceInput": True}), "caption": ("STRING", {"forceInput": True}), "ask": ("STRING", {"default": "{}"}), "end": ("STRING", {"default": ""})}}

    RETURN_TYPES, FUNCTION, OUTPUT_NODE, CATEGORY = ("STRING",), "give", True, "studio"

    def give(self, words, caption, ask, end):
        spec = importlib.util.spec_from_file_location("studio_wan", os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 4, "app", "wan.py"))
        wan = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wan)
        text = wan.write(words=words, caption=caption, **json.loads(ask))
        return {"ui": {"words": [str(words)], "caption": [str(caption)], "prompt": [text]}, "result": ((text + " " + end).strip(),)}


NODE_CLASS_MAPPINGS["StudioPrompt"] = StudioPrompt
