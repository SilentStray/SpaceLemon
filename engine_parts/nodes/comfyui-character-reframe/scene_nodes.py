"""Scene-first path: background at the target aspect first, then the character painted into it."""
import math

import torch

import comfy.model_management
import comfy.samplers
import comfy.utils

from .geometry import rect_px
from .nodes import _resize, CharacterReframeSetup
from .outpaint_nodes import _ksampler, _r64


class CharacterReframeSceneSize:
    """Empty latent for the background, as close to the output frame's aspect as SDXL handles well
    (up to max_aspect : 1, ~1 MP). The rest of the width is added by the scenery extension."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "reframe_info": ("REFRAME_INFO",),
            "megapixels": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 2.0, "step": 0.05}),
            "max_aspect": ("FLOAT", {"default": 2.4, "min": 1.0, "max": 3.0, "step": 0.1, "tooltip":
                "Widest the background is generated in one go (SDXL makes flat, repeating scenery beyond ~2.4:1)"}),
        }}

    RETURN_TYPES = ("LATENT", "INT", "INT")
    RETURN_NAMES = ("latent", "width", "height")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, reframe_info, megapixels, max_aspect):
        TW, TH = reframe_info["target"]
        r = min(max(TW / TH, 1 / max_aspect), max_aspect)
        w = _r64(math.sqrt(megapixels * 1e6 * r))
        h = _r64(w / r)
        lat = torch.zeros([1, 4, h // 8, w // 8], device=comfy.model_management.intermediate_device())
        print(f"[CharacterReframe] scene background: {w}x{h} (frame {TW}x{TH})")
        return ({"samples": lat}, w, h)


class CharacterReframeSceneCanvas:
    """Places the background on the output frame (centred, filling the height - or the width for tall frames)
    and returns the canvas, outpaint mask and info for extending it to the full frame with the Depth Guide /
    Perspective Lines / Perspective Fill / Windowed Outpaint nodes."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "background": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO", {"tooltip": "The output frame (Frame Setup)"}),
            "mask_grow": ("INT", {"default": 24, "min": 0, "max": 256}),
            "mask_feather": ("INT", {"default": 48, "min": 0, "max": 256}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK", "REFRAME_INFO")
    RETURN_NAMES = ("work_canvas", "outpaint_mask", "scene_info")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, background, reframe_info, mask_grow, mask_feather):
        TW, TH = reframe_info["target"]
        g = math.gcd(TW, TH)
        canvas, mask, info, _, _ = CharacterReframeSetup().run(
            background, TW // g, TH // g, "center", "center", 1.0, 0.0, max(TW, TH), 0.0, mask_grow, mask_feather)
        return (canvas, mask, info)


class CharacterReframeSceneCharacter:
    """Paints the character into the finished scene, in the part of the frame the Frame Setup gives her
    (position / subject_scale): that area plus a little context is cropped to ~1 MP and sampled with a soft
    mask (full strength inside her area, fading out into the scene), then refined like a hi-res pass
    (hires_scale, hires_denoise). Because she is drawn into the real scene, light, shadows, contact and
    reflections match. Use the character's full prompt, the Face lock model, and OpenPose if you want a pose."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL", {"tooltip": "Through Differential Diffusion for the soft mask"}),
            "positive": ("CONDITIONING", {"tooltip": "Full prompt: character + scenery"}),
            "negative": ("CONDITIONING",), "vae": ("VAE",),
            "scene": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO", {"tooltip": "The output frame (Frame Setup): where she goes"}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "steps": ("INT", {"default": 28, "min": 1, "max": 100}),
            "cfg": ("FLOAT", {"default": 4.5, "min": 0.0, "max": 30.0, "step": 0.1}),
            "sampler_name": (comfy.samplers.KSampler.SAMPLERS, {"default": "euler_ancestral"}),
            "scheduler": (comfy.samplers.KSampler.SCHEDULERS, {"default": "beta"}),
            "denoise": ("FLOAT", {"default": 0.9, "min": 0.3, "max": 1.0, "step": 0.01, "tooltip":
                "How freely her area is redrawn: 1.0 = from scratch, 0.85-0.9 keeps the scene's layout there"}),
            "context": ("FLOAT", {"default": 0.15, "min": 0.0, "max": 0.6, "step": 0.01, "tooltip":
                "Scene around her area included in the crop (share of her area's size) so she fits in"}),
            "feather": ("FLOAT", {"default": 0.1, "min": 0.0, "max": 0.4, "step": 0.01, "tooltip":
                "How far the redraw fades out past her area (share of its height)"}),
            "crop_megapixels": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 1.6, "step": 0.05}),
            "hires_scale": ("FLOAT", {"default": 1.5, "min": 1.0, "max": 2.0, "step": 0.05}),
            "hires_denoise": ("FLOAT", {"default": 0.45, "min": 0.0, "max": 1.0, "step": 0.01}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("image", "character_mask")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, model, positive, negative, vae, scene, reframe_info, seed, steps, cfg, sampler_name, scheduler,
            denoise, context, feather, crop_megapixels, hires_scale, hires_denoise):
        img = scene[:1, ..., :3].clone()
        _, H, W, _ = img.shape
        x0, y0, x1, y1 = rect_px(reframe_info["rect"], W, H)
        rw, rh = x1 - x0, y1 - y0
        cx0, cy0 = max(0, int(x0 - context * rw)), max(0, int(y0 - context * rh))
        cx1, cy1 = min(W, int(x1 + context * rw)), min(H, int(y1 + context * rh))
        cw, ch = cx1 - cx0, cy1 - cy0
        # soft mask: 1 in her area, fading over feather * height outside it
        yy = torch.arange(cy0, cy1, dtype=torch.float32).view(-1, 1) + 0.5
        xx = torch.arange(cx0, cx1, dtype=torch.float32).view(1, -1) + 0.5
        dx = torch.clamp(torch.maximum(x0 - xx, xx - x1), min=0)
        dy = torch.clamp(torch.maximum(y0 - yy, yy - y1), min=0)
        d = torch.sqrt(dx * dx + dy * dy)
        fp = max(1.0, feather * rh)
        t = (1 - d / fp).clamp(0, 1)
        m = (t * t * (3 - 2 * t)).to(img.device, img.dtype)[None]            # [1,ch,cw]
        crop = img[:, cy0:cy1, cx0:cx1, :]
        ks = _ksampler()

        def sample(src, mega, dn, sd):
            s = math.sqrt(mega * 1e6 / (cw * ch))
            sw, sh = _r64(cw * s), _r64(ch * s)
            win = _resize(src, sw, sh)
            ms = torch.nn.functional.interpolate(m.unsqueeze(1), size=(sh, sw), mode="bilinear").squeeze(1)
            lat = {"samples": vae.encode(win), "noise_mask": ms.reshape((-1, 1, sh, sw))}
            out = ks(model, sd, steps, cfg, sampler_name, scheduler, positive, negative, lat, denoise=dn)[0]
            dec = vae.decode(out["samples"])[..., :3]
            if dec.ndim == 5:
                dec = dec.reshape((-1,) + dec.shape[-3:])
            return _resize(dec[:1].to(img.device, img.dtype), cw, ch), sw, sh

        print(f"[CharacterReframe] scene character: area {rw}x{rh} at ({x0},{y0}) of {W}x{H}, crop {cw}x{ch}")
        mm = m.unsqueeze(-1)
        res, sw, sh = sample(crop, crop_megapixels, denoise, seed)
        res = crop * (1 - mm) + res * mm
        print(f"[CharacterReframe]   drawn at {sw}x{sh}")
        if hires_scale > 1.0 and hires_denoise > 0:
            res2, sw, sh = sample(res, crop_megapixels * hires_scale * hires_scale, hires_denoise, seed + 1)
            res = crop * (1 - mm) + res2 * mm
            print(f"[CharacterReframe]   refined at {sw}x{sh} (denoise {hires_denoise:g})")
        img[:, cy0:cy1, cx0:cx1, :] = res
        full = torch.zeros((1, H, W), dtype=img.dtype, device=img.device)
        full[:, cy0:cy1, cx0:cx1] = m
        return (img.clamp(0, 1), full)


PATHS = ["B: scene first (paint her in)", "A: portrait first (outpaint)"]


class CharacterReframePathSwitch:
    """Picks the framed image from PATH A (portrait + outpaint) or PATH B (scene first, character painted in).
    The inputs are lazy: only the chosen path runs."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"path": (PATHS, {"default": PATHS[0]})},
                "optional": {"a": ("IMAGE", {"lazy": True}), "b": ("IMAGE", {"lazy": True})}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    @staticmethod
    def _key(path):
        return "a" if str(path).startswith("A") else "b"

    def check_lazy_status(self, path, a=None, b=None):
        k = self._key(path)
        return [k] if (a if k == "a" else b) is None else []

    def run(self, path, a=None, b=None):
        k = self._key(path)
        img = a if k == "a" else b
        if img is None:
            raise RuntimeError(f"Character Reframe: PATH {k.upper()} is chosen but its image did not arrive "
                               f"(is that path bypassed or muted?)")
        print(f"[CharacterReframe] path {k.upper()}")
        return (img,)


class CharacterReframeLatentBlank:
    """Grey image the size a latent decodes to: stands in for the portrait when the scene-first path is on, so
    the Frame Setup knows the character's shape without generating a portrait."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, latent):
        _, _, h, w = latent["samples"].shape[:4]
        return (torch.full((1, h * 8, w * 8, 3), 0.5),)


NODE_CLASS_MAPPINGS = {
    "CharacterReframeSceneSize": CharacterReframeSceneSize,
    "CharacterReframeSceneCanvas": CharacterReframeSceneCanvas,
    "CharacterReframeSceneCharacter": CharacterReframeSceneCharacter,
    "CharacterReframePathSwitch": CharacterReframePathSwitch,
    "CharacterReframeLatentBlank": CharacterReframeLatentBlank,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterReframeSceneSize": "Character Reframe: Scene Size (background latent)",
    "CharacterReframeSceneCanvas": "Character Reframe: Scene Canvas (background on the frame)",
    "CharacterReframeSceneCharacter": "Character Reframe: Scene Character (paint her into the scene)",
    "CharacterReframePathSwitch": "Character Reframe: Path Switch",
    "CharacterReframeLatentBlank": "Character Reframe: Latent Blank (portrait shape)",
}
