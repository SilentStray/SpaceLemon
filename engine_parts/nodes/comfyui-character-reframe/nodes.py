"""ComfyUI nodes: place a finished character on any aspect-ratio canvas, outpaint, upscale, paste back."""
import torch
import torch.nn.functional as F

from .geometry import (H_ALIGN, V_ALIGN, canvas_size, target_size, subject_rect, pad_sides, rect_px)
from .scene_text import MODES, extract_scene, build_prompt


def _resize(img, w, h):
    """IMAGE [B,H,W,C] -> [B,h,w,C], antialiased bicubic."""
    x = img.movedim(-1, 1)
    x = F.interpolate(x, size=(h, w), mode="bicubic", antialias=True, align_corners=False)
    return x.clamp(0, 1).movedim(1, -1)


def _gaussian_blur(mask, sigma):
    """MASK [B,H,W] separable gaussian blur with replicate edges."""
    if sigma <= 0:
        return mask
    radius = max(1, int(sigma * 3))
    t = torch.arange(-radius, radius + 1, dtype=mask.dtype, device=mask.device)
    k = torch.exp(-(t ** 2) / (2 * sigma ** 2))
    k = k / k.sum()
    m = mask.unsqueeze(1)
    m = F.conv2d(F.pad(m, (radius, radius, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    m = F.conv2d(F.pad(m, (0, 0, radius, radius), mode="replicate"), k.view(1, 1, -1, 1))
    return m.squeeze(1)


def _pull_push_fill(img, known):
    """Fill unknown pixels with a smooth colour field spread from the known ones (pull-push).

    img [B,H,W,C]; known [1 or B,H,W], 1 = real pixel. Known pixels are returned unchanged.
    Unlike edge replication this has no directional structure, so the sampler can't turn it into streaks.
    """
    x = img.movedim(-1, 1)
    w = known.unsqueeze(1).to(x.device, x.dtype).expand(x.shape[0], -1, -1, -1)
    levels = [(x * w, w)]
    while max(levels[-1][1].shape[-2:]) > 1:
        p, q = levels[-1]
        h, wd = p.shape[-2:]
        pad = (0, wd % 2, 0, h % 2)            # zero pad = unknown, so it doesn't bias the average
        levels.append((F.avg_pool2d(F.pad(p, pad), 2), F.avg_pool2d(F.pad(q, pad), 2)))
    p, q = levels[-1]
    col = p / q.clamp_min(1e-6)
    for p, q in reversed(levels[:-1]):
        up = F.interpolate(col, size=tuple(p.shape[-2:]), mode="bilinear", align_corners=False)
        col = p + up * (1 - q)                 # p = colour * coverage, q = coverage
    return col.clamp(0, 1).movedim(1, -1)


FILLS = ["smooth (no streaks)", "neutral grey", "replicate edges (old)"]


def _edge_ramp(h, w, band, sides, device, dtype):
    """Alpha [h,w]: 1 inside, ramping to 0 over `band` px on the flagged sides (left, top, right, bottom)."""
    alpha = torch.ones((h, w), device=device, dtype=dtype)
    if band <= 0:
        return alpha
    xs = torch.arange(w, device=device, dtype=dtype) + 0.5
    ys = torch.arange(h, device=device, dtype=dtype) + 0.5
    left, top, right, bottom = sides
    if left:
        alpha = torch.minimum(alpha, (xs / band).clamp(0, 1).view(1, w))
    if right:
        alpha = torch.minimum(alpha, ((w - xs) / band).clamp(0, 1).view(1, w))
    if top:
        alpha = torch.minimum(alpha, (ys / band).clamp(0, 1).view(h, 1))
    if bottom:
        alpha = torch.minimum(alpha, ((h - ys) / band).clamp(0, 1).view(h, 1))
    return alpha


class CharacterReframeSetup:
    """All output-frame settings in one place. Builds the padded working canvas + outpaint mask."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "aspect_w": ("INT", {"default": 16, "min": 0, "max": 64,
                                 "tooltip": "0:0 = keep the source aspect (no outpaint unless subject_scale < 1)"}),
            "aspect_h": ("INT", {"default": 9, "min": 0, "max": 64}),
            "horizontal": (H_ALIGN, {"default": "center"}),
            "vertical": (V_ALIGN, {"default": "bottom"}),
            "subject_scale": ("FLOAT", {"default": 1.0, "min": 0.2, "max": 1.0, "step": 0.01,
                                        "tooltip": "Share of the frame's height (or width) the character fills"}),
            "edge_margin": ("FLOAT", {"default": 0.03, "min": 0.0, "max": 0.3, "step": 0.01}),
            "target_long_edge": ("INT", {"default": 3840, "min": 512, "max": 16384, "step": 8,
                                         "tooltip": "Final output long edge in px; short edge follows the aspect"}),
            "work_megapixels": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05,
                                          "tooltip": "Canvas resolution. 0 = native: the character keeps its own "
                                                     "resolution (use with the Windowed Outpaint node). "
                                                     ">0 = whole canvas at that many MP (single-pass outpaint)"}),
            "mask_grow": ("INT", {"default": 24, "min": 0, "max": 256,
                                  "tooltip": "Px (work res) the outpaint reaches into the character edge to hide the seam"}),
            "mask_feather": ("INT", {"default": 48, "min": 0, "max": 256}),
        }, "optional": {
            # optional so workflows/pages saved before this setting existed still run (default = smooth)
            "padding_fill": (FILLS, {"default": FILLS[0],
                                     "tooltip": "What the padding holds before outpainting. 'replicate edges' "
                                                "stretches the border pixels and causes streaks"}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK", "REFRAME_INFO", "INT", "INT")
    RETURN_NAMES = ("work_canvas", "outpaint_mask", "reframe_info", "target_width", "target_height")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, aspect_w, aspect_h, horizontal, vertical, subject_scale, edge_margin,
            target_long_edge, work_megapixels, mask_grow, mask_feather, padding_fill=FILLS[0]):
        _, src_h, src_w, _ = image.shape
        if aspect_w <= 0 or aspect_h <= 0:
            aspect_w, aspect_h = src_w, src_h
        TW, TH = target_size(aspect_w, aspect_h, target_long_edge)
        rect = subject_rect(src_w, src_h, aspect_w, aspect_h, horizontal, vertical, subject_scale, edge_margin)
        if work_megapixels > 0:
            W, H = canvas_size(aspect_w, aspect_h, work_megapixels)
        else:
            # native: canvas density = the character's own pixels, capped at 8 MP and at the target size
            mp = (src_h / rect[3]) * (src_h / rect[3]) * (aspect_w / aspect_h) / 1e6
            mp = min(mp, 8.0, TW * TH / 1e6)
            W, H = canvas_size(aspect_w, aspect_h, max(mp, 0.5))
        sides = pad_sides(rect)
        x0, y0, x1, y1 = rect_px(rect, W, H)

        sub = _resize(image, x1 - x0, y1 - y0)
        dev, dt = image.device, image.dtype
        if padding_fill == "replicate edges (old)":
            canvas = F.pad(sub.movedim(-1, 1), (x0, W - x1, y0, H - y1), mode="replicate").movedim(1, -1)
        else:
            canvas = torch.full((image.shape[0], H, W, image.shape[3]), 0.5, device=dev, dtype=dt)
            canvas[:, y0:y1, x0:x1, :] = sub
            if padding_fill == "smooth (no streaks)" and any(pad_sides(rect)):
                known = torch.zeros((1, H, W), device=dev, dtype=dt)
                known[:, y0:y1, x0:x1] = 1
                canvas = _pull_push_fill(canvas, known)

        if not any(sides):
            mask = torch.zeros((1, H, W), device=dev, dtype=dt)
        else:
            hard = torch.ones((1, H, W), device=dev, dtype=dt)
            hard[:, y0:y1, x0:x1] = 0
            gl, gt, gr, gb = (mask_grow if s else 0 for s in sides)
            hole = torch.ones((1, H, W), device=dev, dtype=dt)
            hy0, hy1 = y0 + gt, max(y0 + gt, y1 - gb)
            hx0, hx1 = x0 + gl, max(x0 + gl, x1 - gr)
            hole[:, hy0:hy1, hx0:hx1] = 0
            mask = torch.maximum(_gaussian_blur(hole, mask_feather / 2.0), hard)

        info = {"rect": rect, "sides": sides, "work": (W, H), "target": (TW, TH),
                "grow": mask_grow, "feather": mask_feather}
        return (canvas, mask, info, TW, TH)


class CharacterReframeResize:
    """Resize the (model-upscaled) outpainted canvas to the exact target resolution."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "reframe_info": ("REFRAME_INFO",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, reframe_info):
        TW, TH = reframe_info["target"]
        return (_resize(image, TW, TH),)


class CharacterReframeOutpaintResult:
    """Picks the outpainted frame when there is padding, else the original image.

    Not lazy any more: in a real run a lazy 'outpainted' input could arrive empty, and the unpadded
    portrait was passed on and stretched to the wide frame. The windowed outpaint returns at once when
    there is no padding, so evaluating it always costs nothing.
    When bypassed, ComfyUI passes 'original' straight through, so turning reframing off is safe.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "original": ("IMAGE",),
            "outpaint_mask": ("MASK",),
            "outpainted": ("IMAGE",),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, original, outpaint_mask, outpainted=None):
        if float(outpaint_mask.max()) > 0:
            if outpainted is None:
                raise RuntimeError("Character Reframe: the frame has padding but no outpainted image arrived")
            mh, mw = outpaint_mask.shape[-2:]
            oh, ow = outpainted.shape[1:3]
            if abs((ow / oh) / (mw / mh) - 1) > 0.02:
                raise RuntimeError(f"Character Reframe: outpainted image is {ow}x{oh} but the frame is {mw}x{mh} "
                                   f"(different shape)")
            return (outpainted,)
        return (original,)


class CharacterReframePaste:
    """Paste the character region back over the refined canvas with a soft seam.

    character_source:
      'separate character image' - character is the bare character image; it is fitted into the rect.
      'crop from full frame'     - character is a full frame (same layout as canvas); only its
                                   character rect is blended over the canvas.
    """

    SOURCES = ["crop from full frame", "separate character image"]

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "canvas": ("IMAGE",),
            "character": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO",),
            "seam_blend": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 4.0, "step": 0.1,
                                     "tooltip": "Seam softness multiplier. 0 = hard paste"}),
            "character_source": (cls.SOURCES, {"default": cls.SOURCES[0]}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, canvas, character, reframe_info, seam_blend, character_source="crop from full frame"):
        _, CH, CW, _ = canvas.shape
        x0, y0, x1, y1 = rect_px(reframe_info["rect"], CW, CH)
        character = character.to(canvas.device, canvas.dtype)
        if character_source == "crop from full frame":
            sub = _resize(character, CW, CH)[:, y0:y1, x0:x1, :]
        else:
            sub = _resize(character, x1 - x0, y1 - y0)
        if sub.shape[0] != canvas.shape[0]:
            sub = sub[:1].expand(canvas.shape[0], -1, -1, -1)
        scale = CW / reframe_info["work"][0]
        band = (reframe_info["grow"] + reframe_info["feather"] * 0.5) * scale * seam_blend
        alpha = _edge_ramp(y1 - y0, x1 - x0, band, reframe_info["sides"], canvas.device, canvas.dtype)
        alpha = alpha.view(1, y1 - y0, x1 - x0, 1)
        out = canvas.clone()
        region = out[:, y0:y1, x0:x1, :]
        out[:, y0:y1, x0:x1, :] = region * (1 - alpha) + sub * alpha
        return (out,)


class CharacterReframeCondSelect:
    """Chooses the tiled-refine prompt.

    Padded frame  -> scenery-only conditioning (the character is restored afterwards anyway).
    No padding    -> full character conditioning (the whole image IS the character).
    All inputs are lazy, so only the chosen pair is encoded.
    """

    @classmethod
    def INPUT_TYPES(cls):
        lazy = {"lazy": True}
        return {"required": {
            "outpaint_mask": ("MASK",),
            "padded_positive": ("CONDITIONING", lazy),
            "padded_negative": ("CONDITIONING", lazy),
            "full_positive": ("CONDITIONING", lazy),
            "full_negative": ("CONDITIONING", lazy),
        }}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING")
    RETURN_NAMES = ("positive", "negative")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    @staticmethod
    def _names(mask):
        if float(mask.max()) > 0:
            return "padded_positive", "padded_negative"
        return "full_positive", "full_negative"

    def check_lazy_status(self, outpaint_mask, **kw):
        return [n for n in self._names(outpaint_mask) if kw.get(n) is None]

    def run(self, outpaint_mask, **kw):
        p, n = self._names(outpaint_mask)
        return (kw[p], kw[n])


class CharacterReframeColorMatch:
    """Per-channel mean/std transfer: pulls a refined image's colours back to a reference.

    Tiled diffusion refines can drift saturation/white balance; this undoes the drift globally
    without touching detail.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "reference": ("IMAGE",),
            "strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, reference, strength):
        if strength <= 0:
            return (image,)
        ref = reference.to(image.device, image.dtype)
        mu_i = image.mean(dim=(1, 2), keepdim=True)
        sd_i = image.std(dim=(1, 2), keepdim=True).clamp_min(1e-4)
        mu_r = ref.mean(dim=(1, 2), keepdim=True)
        sd_r = ref.std(dim=(1, 2), keepdim=True).clamp_min(1e-4)
        matched = (image - mu_i) / sd_i * sd_r + mu_r
        return ((image + (matched - image) * strength).clamp(0, 1),)


class CharacterReframeScenePrompt:
    """Caption of the portrait -> background-only outpaint prompt (person descriptions stripped)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "caption": ("STRING", {"forceInput": True}),
                "mode": (MODES, {"default": MODES[0]}),
                "extra_tags": ("STRING", {"multiline": True, "default":
                    "same location, seamless continuation of the scene, detailed background, photorealistic, "
                    "sharp focus, consistent lighting and perspective"}),
            },
            "optional": {"scenery_prompt": ("STRING", {"forceInput": True})},
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("prompt", "inferred_scene")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, caption, mode, extra_tags, scenery_prompt=""):
        scene = extract_scene(caption)
        return (build_prompt(scene, scenery_prompt, mode, extra_tags), scene)


NODE_CLASS_MAPPINGS = {
    "CharacterReframeSetup": CharacterReframeSetup,
    "CharacterReframeResize": CharacterReframeResize,
    "CharacterReframePaste": CharacterReframePaste,
    "CharacterReframeScenePrompt": CharacterReframeScenePrompt,
    "CharacterReframeOutpaintResult": CharacterReframeOutpaintResult,
    "CharacterReframeCondSelect": CharacterReframeCondSelect,
    "CharacterReframeColorMatch": CharacterReframeColorMatch,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterReframeSetup": "Character Reframe: Frame Setup",
    "CharacterReframeResize": "Character Reframe: Resize To Target",
    "CharacterReframePaste": "Character Reframe: Paste Character",
    "CharacterReframeScenePrompt": "Character Reframe: Scene Prompt From Caption",
    "CharacterReframeOutpaintResult": "Character Reframe: Outpaint Result (skip if no padding)",
    "CharacterReframeCondSelect": "Character Reframe: Refine Prompt Select",
    "CharacterReframeColorMatch": "Character Reframe: Colour Match",
}
