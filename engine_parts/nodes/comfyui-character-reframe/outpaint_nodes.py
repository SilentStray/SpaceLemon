"""Windowed outpaint + 'upscale only if needed' for Character Reframe.

Why windows: one SDXL pass over a wide canvas (e.g. 32:9) has to squeeze it to ~1 MP, which makes it
only ~530 px tall - far outside what SDXL was trained on - and the padding comes out flat and abstract.
Here the padding is generated in SDXL-sized windows (~1 MP, near square) that step outward from the
character. Each window overlaps what is already there, so it continues the real scene at full detail.
"""
import math
import sys

import torch

import comfy.model_management
import comfy.samplers
import comfy.utils

from .nodes import _resize, _gaussian_blur
from .video_nodes import _model_upscale, _prepare_upscaler

SAGE_HEAD_DIMS = (64, 96, 128)


def _sage_safe_controlnet():
    """With --use-sage-attention, the union ControlNet's small control transformer (320 channels, 8 heads =
    head size 40) makes SageAttention 1.x raise 'headdim should be in [64, 96, 128]' on every step; ComfyUI
    then falls back to PyTorch attention and logs an ERROR each time. Send only those calls straight to
    PyTorch attention: same result, no failed Sage attempt, no log spam. Everything else keeps Sage."""
    try:
        import comfy.cldm.cldm as cldm
        import comfy.ldm.modules.attention as att
    except Exception:
        return
    f = getattr(cldm, "optimized_attention", None)
    if f is None or getattr(f, "__name__", "") != "attention_sage" or getattr(f, "_crf_wrapped", False):
        return

    def attention_sage_or_pytorch(q, k, v, heads, *args, **kwargs):
        d = q.shape[-1] if kwargs.get("skip_reshape") else q.shape[-1] // heads
        if d not in SAGE_HEAD_DIMS:
            return att.attention_pytorch(q, k, v, heads, *args, **kwargs)
        return f(q, k, v, heads, *args, **kwargs)
    attention_sage_or_pytorch._crf_wrapped = True
    cldm.optimized_attention = attention_sage_or_pytorch


_sage_safe_controlnet()


def _ksampler():
    mod = sys.modules.get("nodes")            # ComfyUI's own nodes.py (already loaded by the server)
    if mod is None or not hasattr(mod, "common_ksampler"):
        import importlib
        mod = importlib.import_module("nodes")
    return mod.common_ksampler


def _r64(v):
    return max(64, int(round(v / 64.0)) * 64)


def _windows_1d(lo, hi, total, size, overlap):
    """Windows (a, b) along one axis covering the padding [0, lo) and [hi, total), stepping outward
    from the character edge; each window reaches 'overlap' px into what is already known."""
    out = []
    size = min(size, total)
    pos = lo                                   # left / top side, march towards 0
    while pos > 0:
        b = min(total, pos + overlap)
        a = max(0, b - size)
        if a == 0:
            b = size
        out.append((a, b))
        pos = a
    pos = hi                                   # right / bottom side, march towards total
    while pos < total:
        a = max(0, pos - overlap)
        b = min(total, a + size)
        if b == total:
            a = total - size
        out.append((a, b))
        pos = b
    return out


class CharacterReframeOutpaintWindows:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "positive": ("CONDITIONING",),
            "negative": ("CONDITIONING",),
            "vae": ("VAE",),
            "work_canvas": ("IMAGE",),
            "outpaint_mask": ("MASK",),
            "seed": ("INT", {"default": 42, "min": 0, "max": 0xffffffffffffffff}),
            "steps": ("INT", {"default": 30, "min": 1, "max": 150}),
            "cfg": ("FLOAT", {"default": 5.0, "min": 0.0, "max": 30.0, "step": 0.1}),
            "sampler_name": (comfy.samplers.KSampler.SAMPLERS, {"default": "euler_ancestral"}),
            "scheduler": (comfy.samplers.KSampler.SCHEDULERS, {"default": "beta"}),
            "denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
            "window_megapixels": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 2.0, "step": 0.05,
                                            "tooltip": "Size each window is generated at. SDXL: 1.0"}),
            "window_aspect": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 2.0, "step": 0.05,
                                        "tooltip": "Window width/height for side padding (height/width for "
                                                   "top/bottom). 1.0 = square"}),
            "overlap": ("FLOAT", {"default": 0.75, "min": 0.15, "max": 0.9, "step": 0.05,
                                  "tooltip": "Share of each window that is existing image (context to continue)"}),
            "seam_feather": ("INT", {"default": 128, "min": 0, "max": 256,
                                     "tooltip": "Px each new window blends into the previous one"}),
            # required (always shown); they only do something when the matching ControlNet is connected
            "depth_strength": ("FLOAT", {"default": 0.45, "min": 0.0, "max": 2.0, "step": 0.05,
                                         "tooltip": "Depth ControlNet strength (needs depth_control_net + depth_guide). "
                                                    "Keeps horizon, ground and scale continuous"}),
            "depth_end": ("FLOAT", {"default": 0.6, "min": 0.0, "max": 1.0, "step": 0.05,
                                    "tooltip": "Depth guides the first part of the steps (layout); the rest is free"}),
            "line_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05,
                                        "tooltip": "Perspective-line ControlNet strength (needs line_control_net + "
                                                   "line_guide): edges of the scene continue towards their "
                                                   "vanishing points. 0 = off"}),
            "line_end": ("FLOAT", {"default": 0.4, "min": 0.0, "max": 1.0, "step": 0.05,
                                   "tooltip": "Lines guide the first part of the steps; the rest is free"}),
            "fill_denoise": ("FLOAT", {"default": 0.85, "min": 0.3, "max": 1.0, "step": 0.01, "tooltip":
                "With a fill_guide connected (Perspective Fill): the padding starts from the scene carried out "
                "along its perspective and is redrawn at this denoise, so colours, materials and layout follow "
                "the scene. Lower = closer to the fill (0.75 strict, 0.9 freer); 1.0 = ignore the fill"}),
        }, "optional": {
            "depth_control_net": ("CONTROL_NET",),
            "depth_guide": ("IMAGE", {"tooltip": "Canvas-sized depth guide (Character Reframe: Depth Guide)"}),
            "line_control_net": ("CONTROL_NET", {"tooltip": "Canny / lineart / MLSD ControlNet (white lines on black)"}),
            "line_guide": ("IMAGE", {"tooltip": "Canvas-sized line guide (Character Reframe: Perspective Lines)"}),
            "fill_guide": ("IMAGE", {"tooltip": "Canvas with the padding prefilled (Character Reframe: "
                                                "Perspective Fill)"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def _plan(self, unknown, aspect, overlap):
        """Window boxes (y0, y1, x0, x1): side padding first (full-height windows), then top/bottom."""
        _, H, W = unknown.shape
        hard = unknown[0] > 0.5
        known_cols = (~hard).any(dim=0).nonzero()
        known_rows = (~hard).any(dim=1).nonzero()
        if known_cols.numel() == 0:
            return []
        cx0, cx1 = int(known_cols.min()), int(known_cols.max()) + 1
        ry0, ry1 = int(known_rows.min()), int(known_rows.max()) + 1
        boxes = []
        ww = min(W, int(round(H * aspect)))
        for a, b in _windows_1d(cx0, cx1, W, ww, int(ww * overlap)):
            boxes.append((0, H, a, b))
        wh = min(H, int(round(W * aspect)))
        for a, b in _windows_1d(ry0, ry1, H, wh, int(wh * overlap)):
            boxes.append((a, b, 0, W))
        return boxes

    def run(self, model, positive, negative, vae, work_canvas, outpaint_mask, seed, steps, cfg,
            sampler_name, scheduler, denoise, window_megapixels, window_aspect, overlap, seam_feather,
            depth_strength=0.45, depth_end=0.6, line_strength=1.0, line_end=0.4, fill_denoise=0.85,
            depth_control_net=None, depth_guide=None, line_control_net=None, line_guide=None, fill_guide=None):
        use_depth = depth_control_net is not None and depth_guide is not None and depth_strength > 0
        use_line = line_control_net is not None and line_guide is not None and line_strength > 0
        apply_cn = sys.modules["nodes"].ControlNetApplyAdvanced().apply_controlnet if (use_depth or use_line) else None

        def canvas_sized(g):
            g = g[:1, ..., :3].to(work_canvas.device, work_canvas.dtype)
            return _resize(g, work_canvas.shape[2], work_canvas.shape[1]) if g.shape[1:3] != work_canvas.shape[1:3] else g
        guide = canvas_sized(depth_guide) if use_depth else None
        lguide = canvas_sized(line_guide) if use_line else None
        img = work_canvas[:1, ..., :3].clone()
        _, H, W, _ = img.shape
        # .clone(): .to() returns the SAME tensor when nothing changes, and this mask is zeroed window by
        # window below - without a copy the Setup node's mask was wiped and later nodes saw 'no padding'
        unknown = outpaint_mask[:1].to(img.device, img.dtype).clone()
        if unknown.shape[1:] != (H, W):
            unknown = torch.nn.functional.interpolate(unknown.unsqueeze(1), size=(H, W), mode="bilinear").squeeze(1)
        if float(unknown.max()) <= 0:
            return (img,)
        use_fill = fill_guide is not None and fill_denoise < 1.0
        if use_fill:        # padding starts from the scene carried out along its perspective
            fg = canvas_sized(fill_guide)
            um = unknown.unsqueeze(-1)
            img = img * (1 - um) + fg * um
            denoise = min(denoise, fill_denoise)
        boxes = self._plan(unknown, window_aspect, overlap)
        ksampler = _ksampler()
        pbar = comfy.utils.ProgressBar(len(boxes))
        print(f"[CharacterReframe] windowed outpaint: canvas {W}x{H}, {len(boxes)} windows"
              + (f", depth guide {depth_strength:g} until {depth_end:.0%}" if use_depth else "")
              + (f", perspective lines {line_strength:g} until {line_end:.0%}" if use_line else "")
              + (f", perspective fill at denoise {denoise:g}" if use_fill else ""))
        for i, (y0, y1, x0, x1) in enumerate(boxes):
            comfy.model_management.throw_exception_if_processing_interrupted()
            u = unknown[:, y0:y1, x0:x1]
            if float(u.max()) <= 0.01:
                pbar.update(1)
                continue
            # blend ramp: 1 at the edge of what is new, falling smoothly to 0 inside what is there (a plain blur
            # is only 0.5 at that edge - the weight jumped from 1 to 0.5 and left a hard vertical seam)
            m = torch.maximum(u, (2.0 * _gaussian_blur((u > 0.5).to(u.dtype), seam_feather / 2.0)).clamp(0, 1)) \
                if seam_feather else u
            h, w = y1 - y0, x1 - x0
            s = math.sqrt(window_megapixels * 1e6 / (w * h))
            sw, sh = _r64(w * s), _r64(h * s)
            win = _resize(img[:, y0:y1, x0:x1, :], sw, sh)
            m_s = torch.nn.functional.interpolate(m.unsqueeze(1), size=(sh, sw), mode="bilinear").squeeze(1)
            latent = {"samples": vae.encode(win), "noise_mask": m_s.reshape((-1, 1, sh, sw))}
            pos, neg = positive, negative
            if use_depth:
                hint = _resize(guide[:, y0:y1, x0:x1, :], sw, sh)
                pos, neg = apply_cn(pos, neg, depth_control_net, hint, depth_strength, 0.0, depth_end, vae=vae)
            if use_line:     # max-pool before shrinking keeps 1-2 px lines from fading
                crop = lguide[:, y0:y1, x0:x1, :]
                f = max(1, int(round(min(crop.shape[1] / sh, crop.shape[2] / sw))))
                if f > 1:
                    crop = torch.nn.functional.max_pool2d(crop.movedim(-1, 1), f, ceil_mode=True).movedim(1, -1)
                hint = _resize(crop, sw, sh)
                pos, neg = apply_cn(pos, neg, line_control_net, hint, line_strength, 0.0, line_end, vae=vae)
            out = ksampler(model, seed + i, steps, cfg, sampler_name, scheduler, pos, neg, latent,
                           denoise=denoise)[0]
            dec = vae.decode(out["samples"])[..., :3]
            if dec.ndim == 5:
                dec = dec.reshape((-1,) + dec.shape[-3:])
            dec = _resize(dec[:1].to(img.device, img.dtype), w, h)
            mm = m.unsqueeze(-1)
            img[:, y0:y1, x0:x1, :] = img[:, y0:y1, x0:x1, :] * (1 - mm) + dec * mm
            unknown[:, y0:y1, x0:x1] = 0
            print(f"[CharacterReframe]   window {i + 1}/{len(boxes)}: x {x0}-{x1}, y {y0}-{y1} -> sampled at {sw}x{sh}")
            pbar.update(1)
        return (img.clamp(0, 1),)


class CharacterReframeResample:
    """Low-noise resample of the whole framed image in SDXL-sized windows, after the outpaint: redraws every
    part lightly (denoise ~0.3), which removes the flat colour bands / posterised patches the outpaint can
    leave, evens out the texture between portrait and padding and hides window seams. Windows that contain
    the character use `positive` (character + scenery); windows of pure scenery use `scenery_positive`, so
    no extra people appear. Run it before the detailers: they restore face, hands etc. afterwards."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",), "positive": ("CONDITIONING", {"tooltip": "Full prompt (character + scenery)"}),
            "negative": ("CONDITIONING",), "vae": ("VAE",), "image": ("IMAGE",),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "steps": ("INT", {"default": 20, "min": 1, "max": 100}),
            "cfg": ("FLOAT", {"default": 4.5, "min": 0.0, "max": 30.0, "step": 0.1}),
            "sampler_name": (comfy.samplers.KSampler.SAMPLERS, {"default": "euler_ancestral"}),
            "scheduler": (comfy.samplers.KSampler.SCHEDULERS, {"default": "beta"}),
            "denoise": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 1.0, "step": 0.01, "tooltip":
                "0.25-0.35 removes banding and evens the texture without changing the picture; 0 = off"}),
            "window_megapixels": ("FLOAT", {"default": 1.0, "min": 0.5, "max": 2.0, "step": 0.05}),
            "overlap": ("FLOAT", {"default": 0.5, "min": 0.1, "max": 0.9, "step": 0.05}),
            "seam_feather": ("INT", {"default": 128, "min": 0, "max": 256}),
        }, "optional": {
            "scenery_positive": ("CONDITIONING", {"tooltip": "Scenery-only prompt for windows without the character"}),
            "reframe_info": ("REFRAME_INFO", {"tooltip": "Where the character is (Frame Setup)"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, model, positive, negative, vae, image, seed, steps, cfg, sampler_name, scheduler, denoise,
            window_megapixels, overlap, seam_feather, scenery_positive=None, reframe_info=None):
        img = image[:1, ..., :3].clone()
        _, H, W, _ = img.shape
        if denoise <= 0:
            return (img,)
        char = None
        if reframe_info is not None and scenery_positive is not None:
            from .geometry import rect_px
            char = rect_px(reframe_info["rect"], W, H)
        unknown = torch.ones((1, H, W), dtype=img.dtype, device=img.device)
        side = min(H, W)                         # square windows stepping along the long side
        n = max(1, math.ceil((max(H, W) - side) / max(1, side * (1 - overlap))) + 1)
        starts = [round(k * (max(H, W) - side) / max(1, n - 1)) for k in range(n)] if n > 1 else [0]
        boxes = [(0, H, s0, s0 + side) if W >= H else (s0, s0 + side, 0, W) for s0 in starts]
        ksampler = _ksampler()
        pbar = comfy.utils.ProgressBar(len(boxes))
        print(f"[CharacterReframe] resample: {W}x{H} at denoise {denoise:g} in {len(boxes)} windows")
        for i, (y0, y1, x0, x1) in enumerate(boxes):
            comfy.model_management.throw_exception_if_processing_interrupted()
            u = unknown[:, y0:y1, x0:x1]
            if float(u.max()) <= 0.01:
                pbar.update(1)
                continue
            # blend ramp: 1 at the edge of what is new, falling smoothly to 0 inside what is there (a plain blur
            # is only 0.5 at that edge - the weight jumped from 1 to 0.5 and left a hard vertical seam)
            m = torch.maximum(u, (2.0 * _gaussian_blur((u > 0.5).to(u.dtype), seam_feather / 2.0)).clamp(0, 1)) \
                if seam_feather else u
            h, w = y1 - y0, x1 - x0
            s = math.sqrt(window_megapixels * 1e6 / (w * h))
            sw, sh = _r64(w * s), _r64(h * s)
            win = _resize(img[:, y0:y1, x0:x1, :], sw, sh)
            m_s = torch.nn.functional.interpolate(m.unsqueeze(1), size=(sh, sw), mode="bilinear").squeeze(1)
            latent = {"samples": vae.encode(win), "noise_mask": m_s.reshape((-1, 1, sh, sw))}
            pos = positive
            if char is not None:
                ix = max(0, min(x1, char[2]) - max(x0, char[0])) * max(0, min(y1, char[3]) - max(y0, char[1]))
                if ix < 0.03 * w * h:
                    pos = scenery_positive
            out = ksampler(model, seed + i, steps, cfg, sampler_name, scheduler, pos, negative, latent,
                           denoise=denoise)[0]
            dec = vae.decode(out["samples"])[..., :3]
            if dec.ndim == 5:
                dec = dec.reshape((-1,) + dec.shape[-3:])
            dec = _resize(dec[:1].to(img.device, img.dtype), w, h)
            # keep the input's broad tones: at low denoise each window drifts a little in brightness / colour,
            # which shows as soft vertical steps in flat dark areas where windows meet
            ref = img[:, y0:y1, x0:x1, :]
            sg = max(4.0, min(h, w) / 12.0)
            lo = lambda x: _gaussian_blur(x.movedim(-1, 1).reshape(-1, h, w), sg).reshape(1, 3, h, w).movedim(1, -1)
            dec = (dec + lo(ref) - lo(dec)).clamp(0, 1)
            mm = m.unsqueeze(-1)
            img[:, y0:y1, x0:x1, :] = ref * (1 - mm) + dec * mm
            unknown[:, y0:y1, x0:x1] = 0
            pbar.update(1)
        return (img.clamp(0, 1),)


def _smooth1d(v, sigma):
    """1-D gaussian smoothing of a vector (replicate edges)."""
    if sigma <= 0 or v.numel() < 3:
        return v
    return _gaussian_blur(v.reshape(1, -1, 1), sigma).reshape(-1)


def fit_scene_planes(d, rect_box, tau=0.02, max_planes=5, seed=0, band=None, free_space=True, min_support=0.05,
                     vp=None):
    """Finds the flat surfaces of the scene (floor, walls, ceiling, table top, water ...) in a relative
    inverse-depth map d [h,w] (1 = near; Depth Anything output). Under perspective the inverse depth of a
    plane is an affine function of the pixel position, so each surface is d = a*X + b*Y + c in canvas pixels
    and can be extended anywhere on the canvas. Returns a list of (a, b, c) in canvas pixel coordinates.

    A plane is kept only if extending it over the image never hides what the image shows behind it
    (free-space check): a person, lamp or tree trunk at the edge is rejected, a floor or wall is kept.
    band = "left" / "right" / "top" / "bottom": fit only the outer quarter of the image on that side (the
    surfaces an edge row or column is on), usually with free_space=False.
    vp = (x, y) vanishing point in canvas pixels: in one-point perspective every surface that recedes into
    the scene (floor, water, banks, side walls) reaches the far depth on a line through the vanishing point,
    so a receding plane is refitted through 'far at vp' and keeps that fit when it still matches the
    measured depth; a surface facing the camera (no tilt) is left as it is."""
    import numpy as np
    x0, y0, x1, y1 = rect_box
    h, w = y1 - y0, x1 - x0
    hs = 160
    ws = max(8, round(hs * w / h))
    ds = torch.nn.functional.interpolate(d.view(1, 1, *d.shape).float(), size=(hs, ws), mode="area")[0, 0]
    D = ds.clamp(0, 1).numpy().astype(np.float64).ravel()
    jj, ii = np.meshgrid(np.arange(ws), np.arange(hs))
    X = x0 + (jj.ravel() + 0.5) * w / ws
    Y = y0 + (ii.ravel() + 0.5) * h / hs
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    Xn, Yn = (X - cx) / h, (Y - cy) / h                 # normalised for a well-conditioned fit
    A = np.stack([Xn, Yn, np.ones_like(Xn)], 1)
    # the padding continues the picture from its borders: surfaces touching the borders matter most
    bd = np.minimum.reduce([jj.ravel() / ws * w, (ws - 1 - jj.ravel()) / ws * w,
                            ii.ravel() / hs * h, (hs - 1 - ii.ravel()) / hs * h])
    wt = 0.3 + np.exp(-bd / (0.15 * h))
    remaining = np.ones(D.size, bool)
    if band is not None:
        fj, fi = (jj.ravel() + 0.5) / ws, (ii.ravel() + 0.5) / hs
        remaining = {"left": fj < 0.25, "right": fj > 0.75, "top": fi < 0.25, "bottom": fi > 0.75}[band]
        wt = remaining.astype(np.float64)
    rng = np.random.default_rng(seed)
    total = wt.sum()
    planes, tries = [], 0
    while len(planes) < max_planes and tries < 10 and remaining.sum() > 300:
        tries += 1
        idx = np.flatnonzero(remaining)
        p = wt[idx] / wt[idx].sum()
        tri = rng.choice(idx, size=(600, 3), p=p)
        M3 = A[tri]                                      # [n,3,3]
        ok = np.abs(np.linalg.det(M3)) > 1e-6
        if not ok.any():
            break
        P = np.linalg.solve(M3[ok], D[tri][ok][..., None])[..., 0]          # [n,3]
        ev = rng.choice(idx, size=min(idx.size, 5000), replace=False)
        res = np.abs(A[ev] @ P.T - D[ev, None])                               # [ev,n]
        score = (wt[ev, None] * (res < tau)).sum(0)
        pl = P[int(np.argmax(score))]
        for _ in range(3):                               # refine on the inliers
            inl = remaining & (np.abs(A @ pl - D) < tau)
            if inl.sum() < 10:
                break
            sw = np.sqrt(wt[inl])
            pl = np.linalg.lstsq(A[inl] * sw[:, None], D[inl] * sw, rcond=None)[0]
        inl = remaining & (np.abs(A @ pl - D) < tau)
        if vp is not None and inl.sum() >= 10 and np.hypot(pl[0], pl[1]) > 0.05:      # receding surface
            far = float(np.quantile(D, 0.02))
            vxn, vyn = (vp[0] - cx) / h, (vp[1] - cy) / h
            B = np.stack([Xn - vxn, Yn - vyn], 1)
            sw = np.sqrt(wt[inl])
            ab = np.linalg.lstsq(B[inl] * sw[:, None], (D[inl] - far) * sw, rcond=None)[0]
            pc = np.array([ab[0], ab[1], far - ab[0] * vxn - ab[1] * vyn])
            r_free = np.sqrt(np.mean((A[inl] @ pl - D[inl]) ** 2))
            r_vp = np.sqrt(np.mean((A[inl] @ pc - D[inl]) ** 2))
            if r_vp <= max(1.5 * r_free, 0.6 * tau):
                pl = pc
                inl = remaining & (np.abs(A @ pl - D) < tau)
        remaining &= ~inl
        if wt[inl].sum() < min_support * total:
            continue
        if free_space and (A @ pl > D + 0.12).mean() > 0.04:      # would cover what is seen behind it
            continue
        a, b, c = pl                                      # back to canvas pixel coordinates
        planes.append((a / h, b / h, c - a * cx / h - b * cy / h))
    return planes


def perspective_box(d, rect_box, vp, W, H, walls=True, cap=None, reach=0.55):
    """Depth [H,W] of a one-point-perspective box meeting at the vanishing point vp (canvas px): the floor,
    and with walls=True the ceiling and the left / right walls; max(...) over them (seen from inside, the
    nearest surface is what the camera sees), so the depth grows steadily from the vanishing point outward.
    Each surface's depth at the picture's edge is measured in its wedge of the picture (the background in
    that direction from the vanishing point, the character excluded); from there it keeps getting nearer
    all the way to the canvas border, where it reaches `cap`: true walls would come right up to the camera
    just past the picture's edge and leave a flat block, so the gradient is spread over the canvas instead
    (depth = far + (cap - far) * u^g, u = share of the way from the vanishing point to the canvas border).
    Where the picture shows too little of a surface its edge depth is `reach`. d [h,w] relative inverse
    depth at the size of rect_box. Returns None without a usable vanishing point."""
    import numpy as np
    cap = BOX_CAP if cap is None else cap
    x0, y0, x1, y1 = rect_box
    h, w = y1 - y0, x1 - x0
    hs = 160
    ws = max(8, round(hs * w / h))
    D = torch.nn.functional.interpolate(d.view(1, 1, *d.shape).float(), size=(hs, ws), mode="area")[0, 0]
    D = D.clamp(0, 1).numpy().astype(np.float64)
    far = float(np.quantile(D, 0.02))
    bg = ~_foreground_mask(D)
    sy, sx = h / hs, w / ws
    Y, X = np.mgrid[0:hs, 0:ws]
    Xc, Yc = x0 + (X + 0.5) * sx, y0 + (Y + 0.5) * sy
    vx, vy = vp
    dx, dy = Xc - vx, Yc - vy
    r = h / w                                    # wedges split along the picture's diagonals
    #           wedge mask in the picture,  distance,  (axis, sign),  picture edge dist,  canvas border dist
    wedges = {"floor": (dy > np.abs(dx) * r, dy, (1, 1.0), y1 - vy, H - vy),
              "ceiling": (-dy > np.abs(dx) * r, -dy, (1, -1.0), vy - y0, vy),
              "left": (-dx * r > np.abs(dy), -dx, (0, -1.0), vx - x0, vx),
              "right": (dx * r > np.abs(dy), dx, (0, 1.0), x1 - vx, W - vx)}
    Yg = torch.arange(H, dtype=torch.float64).view(-1, 1) + 0.5
    Xg = torch.arange(W, dtype=torch.float64).view(1, -1) + 0.5
    out = torch.full((H, W), far, dtype=torch.float64)
    used = 0
    for name, (m, dist, (axis, sgn), edge_dist, border) in wedges.items():
        if not walls and name != "floor":
            continue
        if edge_dist <= 0.02 * h or border <= edge_dist + 1:   # surface not in view / no padding on that side
            continue
        sel = m & bg & (dist > 0.08 * h)
        e = reach
        if sel.sum() >= 0.02 * hs * ws:          # its depth at the picture's edge, from the measured slope
            k = float(np.quantile((D[sel] - far) / dist[sel], 0.6))
            e = far + k * edge_dist
        e = float(np.clip(e, far + 0.08 * (cap - far), far + 0.9 * (cap - far)))
        u_img = edge_dist / border
        g = np.log((e - far) / (cap - far)) / np.log(u_img)
        g = float(np.clip(g, 0.3, 4.0))
        u = (((Yg - vy) if axis == 1 else (Xg - vx)) * sgn / border).clamp(0, 1)
        out = torch.maximum(out, far + (cap - far) * u ** g)
        used += 1
    return out if used else None


BOX_CAP = 0.8           # nearest the perspective box gets in the padding (1 = touching the camera)
MANMADE_WALLS = 1.8      # man-made score from which room_walls auto turns the walls on


def manmade_score(segs, lengths, rect_box):
    """How much of the picture is built from straight, slanted or level edges (rooms, furniture, buildings,
    streets) rather than organic shapes: total length of the non-upright straight edges / the picture's
    diagonal. Forests and bodies score low (trunks are upright, foliage is not straight)."""
    import numpy as np
    if not len(segs):
        return 0.0
    x0, y0, x1, y1 = rect_box
    ang = np.degrees(np.arctan2(segs[:, 3] - segs[:, 1], segs[:, 2] - segs[:, 0])) % 180
    use = np.abs(ang - 90) > 20
    return float(lengths[use].sum() / np.hypot(x1 - x0, y1 - y0))


def extend_depth(d, W, H, rect_box, falloff_px, bg_quantile=0.35, smooth_px=12, planes=None, vp=None,
                 walls=None):
    """Depth of the character image [h,w] (1 = near, 0 = far) -> depth guide for the whole canvas [H,W].

    The padding follows the scene's perspective: the flat surfaces found in the image (fit_scene_planes)
    are extended over the canvas and the nearest one is what a wider camera would see there (inside a room
    every view ray ends on the first surface it meets), so the floor keeps coming nearer, the walls recede
    at their angle and the room's corners land where they belong. Near the image edge the padding starts
    at the edge's own depth and fades over `falloff_px` to that model, so whatever is cut by the edge (a
    person, a lamp) is not stretched into the padding.
    If no surface is found it falls back to: every row keeps its background depth (`bg_quantile`), the top
    fades to far, the bottom keeps getting nearer at the slope of the bottom rows."""
    x0, y0, x1, y1 = rect_box
    h, w = y1 - y0, x1 - x0
    d = torch.nn.functional.interpolate(d.view(1, 1, *d.shape).float(), size=(h, w), mode="bilinear",
                                        align_corners=False)[0, 0].clamp(0, 1)
    if planes is None:
        planes = fit_scene_planes(d, rect_box, vp=vp)
    Mbox = perspective_box(d, rect_box, vp, W, H, walls=bool(walls)) if vp is not None else None
    box_planes = Mbox is not None
    if walls and box_planes:
        # rooms / streets: the box alone shapes the padding. Measured walls carried straight out come right up
        # to the camera within a few hundred px and leave a flat near-white block, which the sampler paints
        # as a blank wall; the box keeps a gradient towards the vanishing point across the whole padding.
        planes = []
    G = torch.zeros((H, W), dtype=d.dtype)
    G[y0:y1, x0:x1] = d
    sig = max(1.0, h * 0.02)
    far = float(torch.quantile(d.flatten()[::7], 0.02))
    if planes or box_planes:
        Yc = torch.arange(H, dtype=torch.float64).view(-1, 1) + 0.5
        Xc = torch.arange(W, dtype=torch.float64).view(1, -1) + 0.5
        Mo = torch.full((H, W), far, dtype=torch.float64)
        for a, b, c in planes:
            Mo = torch.maximum(Mo, a * Xc + b * Yc + c)
        if box_planes:      # the box converging on the vanishing point
            Mo = torch.maximum(Mo.clamp(max=BOX_CAP), Mbox)
        Mo = Mo.clamp(far, 1.0).to(d.dtype)
        if y1 < H:          # below the picture is nearer the camera even where no flat floor was found
            kk = max(2, int(h * 0.15))
            slope = max(0.0, float(torch.median((d[-1] - d[-1 - kk]) / kk))) if h > kk + 1 else 0.0
            base = torch.full((W,), far, dtype=d.dtype)
            base[x0:x1] = _smooth1d(d[-1], sig)
            ramp = base.view(1, -1) + slope * (torch.arange(y1, H, dtype=d.dtype) - (y1 - 1)).view(-1, 1)
            Mo[y1:] = torch.maximum(Mo[y1:], ramp.clamp(0, 1))
    else:                                                # old behaviour: level rows, far top, nearing bottom
        Mo = torch.full((H, W), far, dtype=d.dtype)
        Mo[y0:y1] = _smooth1d(torch.quantile(d, bg_quantile, dim=1), sig).view(-1, 1)
        if y1 < H:
            kk = max(2, int(h * 0.15))
            slope = max(0.0, float(torch.median((d[-1] - d[-1 - kk]) / kk))) if h > kk + 1 else 0.0
            Mo[y1:] = Mo[y1 - 1].view(1, -1) + slope * (torch.arange(y1, H, dtype=d.dtype) - (y1 - 1)).view(-1, 1)
        Mo = Mo.clamp(0, 1)
    k = max(4, int(w * 0.01))
    L = max(1.0, float(falloff_px))
    tau = 0.02

    fg_near = torch.from_numpy(_foreground_mask(d.numpy()))
    # rows below the horizon-ish band where the floor / water itself is near are not 'the character':
    # only count the near layer above the lowest 25% of the picture
    fg_near[int(0.75 * h):] = False

    def edge_surfaces(side, edge_vals, pos_edge, along):
        """For every row (left/right) or column (top/bottom) of the edge: the plane of the surface it is on,
        fitted in that side's outer band, or None when it is on no flat surface (a body, foliage)."""
        found = [] if (walls and box_planes) else \
            fit_scene_planes(d, rect_box, band=side, free_space=False, min_support=0.04, seed=1, vp=vp)
        if not found:
            return [None] * len(edge_vals)
        P = torch.tensor(found, dtype=torch.float64)                           # [n,3]
        if side in ("left", "right"):
            pred = P[:, 0:1] * pos_edge + P[:, 1:2] * along.view(1, -1) + P[:, 2:3]
        else:
            pred = P[:, 0:1] * along.view(1, -1) + P[:, 1:2] * pos_edge + P[:, 2:3]
        err, lab = (pred - edge_vals.double().view(1, -1)).abs().min(0)
        lab = torch.where(err < 2.5 * tau, lab, torch.full_like(lab, -1)) + 1
        r = max(2, len(edge_vals) // 120)                                      # majority filter vs flicker
        padded = torch.nn.functional.pad(lab.view(1, 1, -1).float(), (r, r), mode="replicate")[0, 0].long()
        lab = torch.mode(padded.unfold(0, 2 * r + 1, 1), dim=1).values - 1
        return [found[i] if i >= 0 else None for i in lab.tolist()]

    def continue_edge(edge_vals, planes_e, M_edge, edge_pos, Xg, Yg, s, M_reg):
        """Rows of padding (columns are passed transposed): the edge's surface continued in perspective,
        matched to the edge value, fading over the falloff into the scene model. A row on no flat surface
        keeps the model's shape, offset to the edge value (the old behaviour)."""
        e = torch.exp(-s / L).double()
        q = M_reg.double() - M_edge.double().view(-1, 1)
        coef = torch.zeros((len(planes_e), 2), dtype=torch.float64)
        on = torch.zeros(len(planes_e), dtype=torch.bool)
        for i, pl in enumerate(planes_e):
            if pl is not None:
                coef[i, 0], coef[i, 1] = pl[0], pl[1]
                on[i] = True
        qp = coef[:, :1] * (Xg - edge_pos[:, :1]) + coef[:, 1:] * (Yg - edge_pos[:, 1:])
        q = torch.where(on.view(-1, 1), qp, q)
        return e * (edge_vals.double().view(-1, 1) + q) + (1 - e) * M_reg.double()

    ys = torch.arange(y0, y1, dtype=torch.float64) + 0.5
    for side, cond in (("left", x0 > 0), ("right", x1 < W)):
        if not cond:
            continue
        ev = _smooth1d((d[:, :k] if side == "left" else d[:, -k:]).mean(1), sig)
        xe = (x0 + k / 2.0) if side == "left" else (x1 - k / 2.0)
        cols = torch.arange(0, x0) if side == "left" else torch.arange(x1, W)
        Xg = (cols.double() + 0.5).view(1, -1)
        s = ((x0 - cols) if side == "left" else (cols - (x1 - 1))).double().view(1, -1)
        M_edge = Mo[y0:y1, x0 if side == "left" else x1 - 1]
        edge_pos = torch.stack([torch.full_like(ys, xe), ys], 1)
        pe = edge_surfaces(side, ev, xe, ys)
        strip = fg_near[:, :k] if side == "left" else fg_near[:, -k:]
        on_char = strip.float().mean(1) > 0.5          # edge row on the character: fade out, don't extend her
        pe = [None if on_char[i] else pl for i, pl in enumerate(pe)]
        blk = continue_edge(ev, pe, M_edge, edge_pos,
                            Xg, ys.view(-1, 1), s, Mo[y0:y1][:, cols])
        G[y0:y1, cols[0]:cols[-1] + 1] = blk.to(d.dtype)
    xs = torch.arange(W, dtype=torch.float64) + 0.5
    for side, cond in (("top", y0 > 0), ("bottom", y1 < H)):
        if not cond:
            continue
        ye_row = y0 if side == "top" else y1 - 1
        ev = _smooth1d(G[ye_row], sig)
        ye = (y0 + k / 2.0) if side == "top" else (y1 - k / 2.0)
        pe = edge_surfaces(side, ev, ye, xs)
        pe = [p if x0 <= j < x1 else None for j, p in enumerate(pe)]            # padding corners: model only
        rows = torch.arange(0, y0) if side == "top" else torch.arange(y1, H)
        Yg = (rows.double() + 0.5).view(1, -1)                                  # transposed: columns as rows
        s = ((ye_row - rows) if side == "top" else (rows - ye_row)).double().view(1, -1)
        edge_pos = torch.stack([xs, torch.full_like(xs, ye)], 1)
        blk = continue_edge(ev, pe, Mo[ye_row], edge_pos, xs.view(-1, 1), Yg, s, Mo[rows].T)
        G[rows[0]:rows[-1] + 1] = blk.T.to(d.dtype)
    if smooth_px > 0:                       # soften the guessed part only; the measured depth stays exact
        pad = torch.ones((1, H, W), dtype=d.dtype)
        pad[:, y0:y1, x0:x1] = 0
        a = _gaussian_blur(pad, smooth_px / 2.0)[0].clamp(0, 1)
        a = torch.maximum(a, pad[0])
        G = G * (1 - a) + _gaussian_blur(G.unsqueeze(0), smooth_px)[0] * a
    return G.clamp(0, 1)


class CharacterReframeDepthGuide:
    """Depth map of the character image -> depth guide for the whole padded canvas, for a depth ControlNet
    in the Windowed Outpaint. Finds the scene's flat surfaces (floor, walls, water ...) and extends them in
    perspective, so the padding is the same room / place seen by a wider camera."""

    MODELS = ["depth_anything_v2_vits.pth", "depth_anything_v2_vitb.pth", "depth_anything_v2_vitl.pth"]

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "The character image (portrait) whose depth is measured"}),
            "depth_model": (cls.MODELS, {"default": cls.MODELS[0], "tooltip":
                "Depth Anything V2 (via comfyui_controlnet_aux, downloaded on first use). vits = Small, 95 MB, "
                "Apache-2.0. vitb / vitl = larger, CC-BY-NC (non-commercial)."}),
            "work_canvas": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO",),
            "edge_falloff": ("FLOAT", {"default": 0.15, "min": 0.01, "max": 1.0, "step": 0.01,
                                       "tooltip": "How far (share of the character's height) the depth at the image edge "
                                                  "reaches into the padding before it fades into the scene's "
                                                  "surfaces (floor, walls ...) extended in perspective"}),
            "background_level": ("FLOAT", {"default": 0.35, "min": 0.0, "max": 1.0, "step": 0.05,
                                           "tooltip": "Only used when no flat surfaces are found: which depth "
                                                      "of each row counts as background (0 = farthest, 0.5 = median)"}),
            "vanishing_point": (["auto", "manual"], {"default": "auto", "tooltip":
                "auto: worked out from the image - where its edges, ground and water lines converge (tree "
                "trunks and the character are ignored), height guided by the depth horizon. manual: vp_x / "
                "vp_y. The receding surfaces of the depth guide and the perspective lines both converge on it; "
                "check 'Perspective lines preview' (red dot)."}),
            "vp_x": ("FLOAT", {"default": 0.5, "min": -2.0, "max": 3.0, "step": 0.01,
                               "tooltip": "manual vanishing point, share of the image width (0 = left edge)"}),
            "vp_y": ("FLOAT", {"default": 0.6, "min": -2.0, "max": 3.0, "step": 0.01,
                               "tooltip": "manual vanishing point, share of the image height (0 = top)"}),
            "room_walls": (["auto", "on", "off"], {"default": "auto", "tooltip":
                "The padding's depth is a perspective box converging on the vanishing point. The floor / "
                "ground always gets nearer away from it; on: the side walls and the ceiling do too (rooms, "
                "streets, buildings, furniture); off: only the floor (open landscapes, forests, sky). auto: on "
                "when the picture is built from straight slanted / level edges (man-made)."}),
        }, "optional": {
            "depth": ("IMAGE", {"tooltip": "Use this depth map (near = bright) instead of measuring one"}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE", "PERSPECTIVE")
    RETURN_NAMES = ("depth_guide", "portrait_depth", "perspective")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    @staticmethod
    def _measure(image, model_name):
        import os
        import numpy as np
        try:
            from custom_controlnet_aux.depth_anything_v2 import DepthAnythingV2Detector
        except ImportError:
            import folder_paths
            src = os.path.join(os.path.dirname(folder_paths.__file__), "custom_nodes", "comfyui_controlnet_aux", "src")
            sys.path.insert(0, src)
            try:
                from custom_controlnet_aux.depth_anything_v2 import DepthAnythingV2Detector
            except ImportError as e:
                raise RuntimeError("Character Reframe: the Depth Guide needs the comfyui_controlnet_aux node pack "
                                   "(Depth Anything V2)") from e
        dev = comfy.model_management.get_torch_device()
        det = DepthAnythingV2Detector.from_pretrained(filename=model_name).to(dev)
        try:
            arr = (image[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
            dmap = det(arr, detect_resolution=1024, max_depth=1)
        finally:
            del det
            comfy.model_management.soft_empty_cache()
        return torch.from_numpy(dmap[..., 0].astype(np.float32) / 255)

    def run(self, image, depth_model, work_canvas, reframe_info, edge_falloff, background_level,
            vanishing_point="auto", vp_x=0.5, vp_y=0.6, room_walls="auto", depth=None):
        import numpy as np
        from .geometry import rect_px
        _, H, W, _ = work_canvas.shape
        box = rect_px(reframe_info["rect"], W, H)
        d = depth[0, ..., :3].float().mean(-1).cpu() if depth is not None else self._measure(image, depth_model)
        bw, bh = box[2] - box[0], box[3] - box[1]
        arr = (image[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
        persp = estimate_vanishing_point(arr, box, d)
        if vanishing_point == "manual":
            persp.update(vp=(box[0] + vp_x * bw, box[1] + vp_y * bh), source="manual")
        vp = persp["vp"]
        walls = {"on": True, "off": False}.get(room_walls, persp["manmade"] >= MANMADE_WALLS)
        persp["walls"] = walls
        planes = fit_scene_planes(d, box, vp=vp)
        G = extend_depth(d, W, H, box, edge_falloff * bh, background_level, planes=planes, vp=vp, walls=walls)
        print(f"[CharacterReframe] depth guide: {W}x{H} from {'given depth' if depth is not None else depth_model}; "
              f"vanishing point ({(vp[0] - box[0]) / bw:.2f}, {(vp[1] - box[1]) / bh:.2f}) from {persp['source']}; "
              + f"perspective box: floor{' + walls + ceiling' if walls else ' only'} (room_walls {room_walls}, "
                f"man-made score {persp['manmade']:.1f}); {len(planes)} measured surface(s)")
        as_img = lambda x: x.reshape(1, *x.shape, 1).expand(1, *x.shape, 3).contiguous().to(work_canvas.dtype)
        return (as_img(G), as_img(d), persp)


class CharacterReframeUpscaleToFit:
    """Model-upscales only when the image is smaller than it will be shown, then sizes it.

    'full frame -> target size' : output is exactly the target resolution.
    'character -> its rect'     : output is the character at the size it fills in the target frame
                                  (the paste node places it).
    """
    FITS = ["full frame -> target size", "character -> its rect"]

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "upscale_model": ("UPSCALE_MODEL",),
            "reframe_info": ("REFRAME_INFO",),
            "fit": (cls.FITS, {"default": cls.FITS[0]}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, upscale_model, reframe_info, fit):
        TW, TH = reframe_info["target"]
        if fit == self.FITS[1]:
            _, _, rw, rh = reframe_info["rect"]
            TW, TH = max(1, int(round(rw * TW))), max(1, int(round(rh * TH)))
        img = image[..., :3]
        _, h, w, _ = img.shape
        if abs((w / h) / (TW / TH) - 1) > 0.02:
            raise RuntimeError(f"Character Reframe: image is {w}x{h} but it should fill {TW}x{TH}; refusing to "
                               f"stretch it ({fit}). The outpaint result probably didn't arrive.")
        if w < TW * 0.98 or h < TH * 0.98:
            device = _prepare_upscaler(upscale_model)
            outs = []
            for b in range(img.shape[0]):
                cur = img[b:b + 1]
                # x4 model, repeated only while still too small (a 1080p frame for a 4K target = one pass)
                while cur.shape[2] < TW * 0.98 or cur.shape[1] < TH * 0.98:
                    cur = _model_upscale(upscale_model, cur, device)
                outs.append(_resize(cur, TW, TH).cpu())
            print(f"[CharacterReframe] upscale to fit: {w}x{h} -> model -> {TW}x{TH}")
            return (torch.cat(outs, 0),)
        print(f"[CharacterReframe] upscale to fit: {w}x{h} already >= {TW}x{TH}, resized only")
        return (_resize(img, TW, TH),)


class CharacterReframeBackgroundPeople:
    """Keeps only the small (background) people from a person detection, so the main characters -
    already detailed - are left alone. Size is measured as a share of the frame height, so it works
    at any resolution."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "segs": ("SEGS",),
            "max_height": ("FLOAT", {"default": 0.5, "min": 0.05, "max": 1.0, "step": 0.05,
                                     "tooltip": "People taller than this share of the frame height are main "
                                                "characters and are skipped"}),
            "min_height_px": ("INT", {"default": 24, "min": 0, "max": 2048,
                                      "tooltip": "Ignore specks smaller than this"}),
        }}

    RETURN_TYPES = ("SEGS", "INT")
    RETURN_NAMES = ("segs", "count")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, segs, max_height, min_height_px):
        shape, items = segs
        H = shape[0]
        keep = [s for s in items if min_height_px <= (s.bbox[3] - s.bbox[1]) <= max_height * H]
        print(f"[CharacterReframe] background people: {len(keep)} of {len(items)} detected "
              f"(<= {max_height:.0%} of frame height)")
        return ((shape, keep), len(keep))


def _vanishing_points(segs, lengths, n_vp=2, tol_deg=2.0, iters=1500, seed=0):
    """segs [n,4] (x1,y1,x2,y2) -> list of (vp_homogeneous [3], inlier mask). RANSAC on line pairs; a line is
    an inlier when its direction points at the vanishing point within tol_deg (finite or at infinity)."""
    import numpy as np
    rng = np.random.default_rng(seed)
    p1 = np.c_[segs[:, :2], np.ones(len(segs))]
    p2 = np.c_[segs[:, 2:], np.ones(len(segs))]
    L = np.cross(p1, p2)
    mid = (segs[:, :2] + segs[:, 2:]) / 2
    dirs = segs[:, 2:] - segs[:, :2]
    dirs = dirs / np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-9)
    cos_tol = np.cos(np.radians(tol_deg))

    def inliers(vp, pool):
        if abs(vp[2]) < 1e-9:
            to = np.broadcast_to(vp[:2], mid.shape)
        else:
            to = vp[:2] / vp[2] - mid
        to = to / np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-9)
        return pool & (np.abs((to * dirs).sum(1)) > cos_tol)

    out, pool = [], np.ones(len(segs), bool)
    total = lengths.sum()
    for _ in range(n_vp):
        idx = np.flatnonzero(pool)
        if idx.size < 4:
            break
        p = lengths[idx] / lengths[idx].sum()
        best, best_s = None, 0.0
        pairs = rng.choice(idx, size=(iters, 2), p=p)
        for a, b in pairs:
            if a == b:
                continue
            vp = np.cross(L[a], L[b])
            n = np.linalg.norm(vp)
            if n < 1e-12:
                continue
            vp = vp / n
            s = lengths[inliers(vp, pool)].sum()
            if s > best_s:
                best, best_s = vp, s
        if best is None or best_s < 0.08 * total:
            break
        m = inliers(best, pool)
        if m.sum() < 3:
            break
        out.append((best, m))
        pool &= ~m
    return out


def _refine_vp(vp, segs, lengths, h, tol_deg=3.0, max_shift=0.12):
    """Edges that point at vp (within tol) pull it to their common intersection (length-weighted least
    squares), if that stays within max_shift * h. Returns (vp, inlier mask)."""
    import numpy as np
    if len(segs) == 0:
        return vp, np.zeros(0, bool)
    mid = (segs[:, :2] + segs[:, 2:]) / 2
    dirs = segs[:, 2:] - segs[:, :2]
    dirs /= np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-9)

    def inl(v):
        to = np.asarray(v) - mid
        to /= np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-9)
        return np.abs((to * dirs).sum(1)) > np.cos(np.radians(tol_deg))
    m = inl(vp)
    if m.sum() >= 3 and lengths[m].sum() > 0:
        nrm = np.c_[-dirs[m, 1], dirs[m, 0]]                          # unit normals of the inlier lines
        cst = -(nrm * mid[m]).sum(1)
        wts = np.sqrt(lengths[m])
        sol = np.linalg.lstsq(nrm * wts[:, None], -cst * wts, rcond=None)[0]
        if np.hypot(*(sol - np.asarray(vp))) < max_shift * h:
            vp = (float(sol[0]), float(sol[1]))
            m = inl(vp)
    return vp, m


def _edge_vanishing_point(segs, lengths, box, tol_deg=2.0, iters=3000, seed=0):
    """One-point vanishing point of a man-made scene from its straight edges: the point (near the picture,
    within half a picture of it) that the most edge length points at, counting only slanted edges (not
    upright, not level) and only if they come from several directions - floor, ceiling and wall edges
    converge from all sides, a single slanted object's parallel edges do not. -> ((x, y), support share)
    or (None, 0)."""
    import numpy as np
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if len(segs) < 4:
        return None, 0.0
    ang = np.degrees(np.arctan2(segs[:, 3] - segs[:, 1], segs[:, 2] - segs[:, 0])) % 180
    ob = (np.abs(ang - 90) > 12) & (np.minimum(ang, 180 - ang) > 6)
    S, Ln, A = segs[ob], lengths[ob], ang[ob]
    if len(S) < 4:
        return None, 0.0
    p1 = np.c_[S[:, :2], np.ones(len(S))]
    L = np.cross(p1, np.c_[S[:, 2:], np.ones(len(S))])
    mid = (S[:, :2] + S[:, 2:]) / 2
    dirs = (S[:, 2:] - S[:, :2]) / np.maximum(Ln[:, None], 1e-9)
    cos_t = np.cos(np.radians(tol_deg))
    rng = np.random.default_rng(seed)
    pairs = rng.choice(len(S), size=(iters, 2), p=Ln / Ln.sum())
    best, best_s = None, 0.0
    for a, b in pairs:
        if a == b or abs((A[a] - A[b] + 90) % 180 - 90) < 10:      # near-parallel pair: no clear meeting
            continue
        v = np.cross(L[a], L[b])
        if abs(v[2]) < 1e-12:
            continue
        v = v[:2] / v[2]
        if not (x0 - 0.5 * bw <= v[0] <= x1 + 0.5 * bw and y0 - 0.5 * bh <= v[1] <= y1 + 0.5 * bh):
            continue
        to = v - mid
        to /= np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-9)
        m = np.abs((to * dirs).sum(1)) > cos_t
        if m.sum() < 4:
            continue
        # spread: the inlier edges must come from several directions around the point
        sides = np.unique(np.floor(np.degrees(np.arctan2(mid[m, 1] - v[1], mid[m, 0] - v[0])) / 60))
        if len(sides) < 3:
            continue
        s = Ln[m].sum()
        if s > best_s:
            best, best_s = (float(v[0]), float(v[1])), s
    if best is None:
        return None, 0.0
    best, _ = _refine_vp(best, S, Ln, bh, tol_deg=tol_deg, max_shift=0.05)
    return best, float(best_s / Ln.sum())


def _depth_horizon(d, box):
    """Horizon height (canvas y) from depth. Per row, the far end of the depths (20th percentile) follows
    the background and ground, never the character in front. Down the picture that profile stays at the
    far depth, then rises where the floor / water starts: the bend is the horizon (best fit of 'flat, then
    a straight rise'). None if there is no clear rise."""
    import numpy as np
    x0, y0, x1, y1 = box
    h, w = y1 - y0, x1 - x0
    hs = 160
    ws = max(8, round(hs * w / h))
    ds = torch.nn.functional.interpolate(d.view(1, 1, *d.shape).float(), size=(hs, ws), mode="area")[0, 0]
    prof = np.quantile(ds.clamp(0, 1).numpy().astype(np.float64), 0.2, axis=1)
    prof = np.convolve(np.pad(prof, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    ys = (np.arange(hs) + 0.5) / hs
    best, best_k = np.inf, None
    for k in range(int(0.1 * hs), int(0.95 * hs)):
        top = prof[:k]
        yb, pb = ys[k:] - ys[k], prof[k:] - top.mean()
        s = max(0.0, float((yb * pb).sum() / max((yb * yb).sum(), 1e-9)))    # rise through the bend
        sse = ((top - top.mean()) ** 2).sum() + ((pb - s * yb) ** 2).sum()
        if sse < best:
            best, best_k, best_s = sse, k, s
    if best_k is None or best_s * (1 - ys[best_k]) < 0.15:                    # no real floor rising
        return None
    return float(y0 + ys[best_k] * h)


def _detect_segments(img, box, min_length, dd=None):
    """Straight edges (OpenCV LSD) of the portrait in canvas coordinates, without edges on near things
    (the character) when a depth map dd [bh,bw] (numpy, 1 = near) is given. -> (segs [n,4], lengths [n])"""
    import cv2
    import numpy as np
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    s = 1024 / max(img.shape[:2])
    small = cv2.resize(img, (max(8, round(img.shape[1] * s)), max(8, round(img.shape[0] * s))),
                       interpolation=cv2.INTER_AREA)
    segs = cv2.createLineSegmentDetector(0).detect(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY))[0]
    segs = np.zeros((0, 4)) if segs is None else segs.reshape(-1, 4).astype(np.float64)
    sx, sy = bw / small.shape[1], bh / small.shape[0]
    segs = segs * np.array([sx, sy, sx, sy]) + np.array([x0, y0, x0, y0])
    lengths = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    keep = lengths >= min_length * np.hypot(bw, bh)
    if dd is not None and len(segs):
        mx = np.clip(((segs[:, 0] + segs[:, 2]) / 2 - x0).astype(int), 0, bw - 1)
        my = np.clip(((segs[:, 1] + segs[:, 3]) / 2 - y0).astype(int), 0, bh - 1)
        keep &= ~_foreground_mask(dd)[my, mx]
    return segs[keep], lengths[keep]


def _foreground_mask(dd):
    """Near layer (the character, things right in front) of a relative inverse-depth map dd [h,w] numpy:
    Otsu split of the depth histogram into a near and a far layer."""
    import numpy as np
    hist, edges = np.histogram(dd, bins=128, range=(0.0, 1.0))
    p = hist.astype(np.float64) / max(hist.sum(), 1)
    w0 = np.cumsum(p)
    mu = np.cumsum(p * (edges[:-1] + edges[1:]) / 2)
    between = (mu[-1] * w0 - mu) ** 2 / np.maximum(w0 * (1 - w0), 1e-12)
    thr = edges[int(np.argmax(between)) + 1]
    return dd > thr


def _far_column(dd, fg, yh_rel):
    """Column where the visible background goes farthest (the opening the river / path / corridor runs
    into), in image pixels, plus a 0..1 contrast. dd [h,w] numpy 1 = near, fg = near-layer mask, yh_rel =
    horizon row in image pixels or None. Only rows above the horizon count."""
    import numpy as np
    h, w = dd.shape
    r1 = int(np.clip(yh_rel if yh_rel is not None else 0.6 * h, 0.2 * h, h))        # the opening lies above the horizon
    sub, bg = dd[:r1], ~fg[:r1]
    cnt = bg.sum(0)
    col = np.where(cnt >= 0.05 * r1, (sub * bg).sum(0) / np.maximum(cnt, 1), np.nan)
    if np.isnan(col).all():
        return None, 0.0
    xs = np.arange(w)
    good = ~np.isnan(col)
    col = np.interp(xs, xs[good], col[good])
    col = _smooth1d(torch.from_numpy(col.astype(np.float32)), max(1.0, 0.02 * w)).numpy().astype(np.float64)
    col = col + 0.01 * ((xs - w / 2) / (w / 2)) ** 2           # ties go to the middle
    col[~good] = np.inf                                         # hidden behind the character: no evidence
    edge = int(0.03 * w)
    x = edge + int(np.argmin(col[edge: w - edge]))
    fin = col[np.isfinite(col)]
    contrast = float((np.median(fin) - col[x]) / max(np.median(fin), 1e-6))
    return float(x), contrast


def estimate_vanishing_point(img, box, d=None, min_length=0.04):
    """One-point vanishing point of the portrait (img [h,w,3] uint8 at box on the canvas). d = relative
    inverse depth [h',w'] (torch) or None. -> dict(vp=(x, y) canvas px, horizon=y or None, source=str,
    confidence=float)."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    dd, yh = None, None
    if d is not None:
        dd = torch.nn.functional.interpolate(d.view(1, 1, *d.shape).float(), size=(bh, bw),
                                             mode="area")[0, 0].clamp(0, 1).numpy()
        yh = _depth_horizon(d, box)
    segs, lengths = _detect_segments(img, box, min_length, dd)
    import numpy as np
    xv, conf, parts = None, 0.0, []
    if dd is not None:
        fg = _foreground_mask(dd)
        xr, conf = _far_column(dd, fg, (yh - y0) if yh is not None else None)
        if xr is not None and conf > 0.03:
            xv = x0 + xr
            parts.append("farthest opening")
    if xv is None:
        xv = (x0 + x1) / 2.0
        parts.append("image centre (no clear opening)")
    yv = yh if yh is not None else y0 + 0.5 * bh
    parts.append("depth horizon" if yh is not None else "middle height (no horizon found)")
    vp = (xv, yv)
    manmade = manmade_score(segs, lengths, box)
    if manmade >= MANMADE_WALLS:                 # rooms, streets: the straight edges converge on it
        ve, share = _edge_vanishing_point(segs, lengths, box)
        if ve is not None and share >= 0.15:
            return {"vp": ve, "horizon": yh, "source": f"straight edges converging ({share:.0%} of their length)",
                    "confidence": share, "box": tuple(box), "manmade": manmade}
    if len(segs):                                # straight edges (rooms, buildings) pull it onto their meeting point
        ang = np.degrees(np.arctan2(segs[:, 3] - segs[:, 1], segs[:, 2] - segs[:, 0])) % 180
        ob = (np.abs(ang - 90) > 20) & (np.minimum(ang, 180 - ang) > 8)
        vp2, m = _refine_vp(vp, segs[ob], lengths[ob], bh, tol_deg=4.0, max_shift=0.12)
        if m.sum() >= 3 and vp2 != vp:
            vp = vp2
            parts.append(f"{int(m.sum())} straight edges")
    return {"vp": (float(vp[0]), float(vp[1])), "horizon": yh, "source": " + ".join(parts),
            "confidence": float(conf), "box": tuple(box), "manmade": manmade}


def perspective_lines(img, box, W, H, vp, reach=0.35, min_length=0.04, depth=None, rays=12):
    """Portrait image [h,w,3] uint8 placed at box on a WxH canvas, vanishing point vp (canvas px) ->
    (line guide [H,W] float 0..1, preview [H,W,3] uint8, info str). Draws `rays` faint perspective rays
    from the vanishing point through the padding, and the scene's straight edges that point at it or are
    level, continued into the padding along their perspective line, fading out over `reach`."""
    import cv2
    import numpy as np
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    dd = None
    if depth is not None:
        dd = torch.nn.functional.interpolate(depth.view(1, 1, *depth.shape).float(), size=(bh, bw),
                                             mode="area")[0, 0].clamp(0, 1).numpy()
    segs, lengths = _detect_segments(img, box, min_length, dd)
    ang = np.degrees(np.arctan2(segs[:, 3] - segs[:, 1], segs[:, 2] - segs[:, 0])) % 180
    level = (ang < 5) | (ang > 175)
    upright = np.abs(ang - 90) < 20
    oblique = ~(level | upright)
    _, m_ob = _refine_vp(vp, segs[oblique], lengths[oblique], bh, max_shift=0.0)
    label = np.full(len(segs), -1)
    label[level] = 10
    label[np.flatnonzero(oblique)[m_ob]] = 0
    # horizon: through the vanishing point, tilted like the scene's level edges (they run parallel to it)
    roll = 0.0                  # level unless many level edges agree on a tilt (a rolled camera is rare)
    if level.sum() >= 8:
        sa = np.degrees(np.arctan2(segs[level, 3] - segs[level, 1], segs[level, 2] - segs[level, 0]))
        sa = (sa + 90) % 180 - 90
        o = np.argsort(sa)
        cw = np.cumsum(lengths[level][o])
        med = float(sa[o][np.searchsorted(cw, cw[-1] / 2)])
        if np.median(np.abs(sa - med)) < 1.0 and abs(med) > 0.5:
            roll = med

    guide = np.zeros((H, W), np.float32)
    preview = np.zeros((H, W, 3), np.uint8)
    thick = max(1, round(bh / 600))
    yy, xx = np.mgrid[0:H, 0:W]
    outside = np.maximum.reduce([x0 - xx, xx - (x1 - 1), y0 - yy, yy - (y1 - 1), np.zeros_like(xx)]).astype(np.float32)
    pad_w = max(x0, W - x1, y0, H - y1, 1)
    fade = np.clip(1 - outside / (reach * pad_w), 0, 1) * (outside > 0)
    if rays > 0:
        layer = np.zeros((H, W), np.float32)
        big = 4 * (W + H)
        for k in range(rays):
            th = np.radians(360.0 * (k + 0.5) / rays)
            p1 = (round(vp[0] + big * np.cos(th)), round(vp[1] + big * np.sin(th)))
            cv2.line(layer, (round(vp[0]), round(vp[1])), p1, 1.0, thick, cv2.LINE_AA)
            cv2.line(preview, (round(vp[0]), round(vp[1])), p1, (170, 20, 40), thick + 2, cv2.LINE_AA)
        np.maximum(guide, layer * fade * 0.6, out=guide)
    big = 4 * (W + H)
    hd = np.array([np.cos(np.radians(roll)), np.sin(np.radians(roll))])
    hp0 = (round(vp[0] - big * hd[0]), round(vp[1] - big * hd[1]))
    hp1 = (round(vp[0] + big * hd[0]), round(vp[1] + big * hd[1]))
    hl = np.zeros((H, W), np.float32)
    cv2.line(hl, hp0, hp1, 1.0, thick, cv2.LINE_AA)
    np.maximum(guide, hl * np.clip(fade * 1.5, 0, 1) * 0.8, out=guide)
    cv2.line(preview, hp0, hp1, (255, 210, 0), thick + 2, cv2.LINE_AA)
    cv2.circle(preview, (round(vp[0]), round(vp[1])), 6 * thick, (255, 40, 60), -1, cv2.LINE_AA)
    colors = {0: (255, 80, 80), 10: (90, 160, 255)}
    margin = 0.03 * min(bw, bh)
    diag = np.hypot(bw, bh)
    n_ext, done = 0, []
    for (ax, ay, bx, by), lab, ln in zip(segs, label, lengths):
        if lab < 0:
            continue
        col = colors[lab]
        cv2.line(guide, (round(ax), round(ay)), (round(bx), round(by)), 1.0, thick, cv2.LINE_AA)
        cv2.line(preview, (round(ax), round(ay)), (round(bx), round(by)), col, thick + 1, cv2.LINE_AA)
        for (ex, ey), (ox, oy) in (((ax, ay), (bx, by)), ((bx, by), (ax, ay))):
            dvec = np.array([ex - ox, ey - oy])
            dvec /= max(np.linalg.norm(dvec), 1e-9)
            if lab == 0:                                               # exactly along the ray from the VP
                v = np.array([ex - vp[0], ey - vp[1]])
                if np.linalg.norm(v) > 1e-6:
                    v /= np.linalg.norm(v)
                    dvec = v if (v @ dvec) >= 0 else -v
            pad = None
            if ex - x0 < margin and x0 > 0 and dvec[0] < -0.5:
                pad = x0 / -dvec[0]
            elif x1 - ex < margin and x1 < W and dvec[0] > 0.5:
                pad = (W - x1) / dvec[0]
            elif ey - y0 < margin and y0 > 0 and dvec[1] < -0.5:
                pad = y0 / -dvec[1]
            elif y1 - ey < margin and y1 < H and dvec[1] > 0.5:
                pad = (H - y1) / dvec[1]
            if pad is None or ln < 2 * min_length * diag:
                continue
            a_deg = np.degrees(np.arctan2(dvec[1], dvec[0]))
            if any(np.hypot(ex - qx, ey - qy) < 0.06 * bh and abs((a_deg - qa + 180) % 360 - 180) < 6
                   for qx, qy, qa in done):
                continue
            done.append((ex, ey, a_deg))
            n_ext += 1
            length = reach * pad
            steps = max(2, int(length / max(4, 2 * thick)))
            for i in range(steps):
                t0, t1 = i / steps, (i + 1) / steps
                a_ = 1.0 - t0
                q0 = (round(ex + dvec[0] * length * t0), round(ey + dvec[1] * length * t0))
                q1 = (round(ex + dvec[0] * length * t1), round(ey + dvec[1] * length * t1))
                seg = np.zeros_like(guide)
                cv2.line(seg, q0, q1, a_, thick, cv2.LINE_AA)
                np.maximum(guide, seg, out=guide)
                cv2.line(preview, q0, q1, tuple(int(c * a_) for c in col), thick + 1, cv2.LINE_AA)
    info = (f"horizon through it at {roll:+.1f} deg, "
            f"{int((label == 0).sum())} edges point at the vanishing point, {int(level.sum())} level, "
            f"{rays} rays, {n_ext} edges continued into the padding")
    return guide, preview, info


class CharacterReframePerspectiveLines:
    """Perspective line guide for the Windowed Outpaint: rays from the scene's vanishing point and the
    scene's edges continued into the padding along them, as white lines on black for a canny / lineart /
    MLSD ControlNet. Uses the vanishing point the Depth Guide found (perspective input), so depth and lines
    agree; without it, it estimates one itself."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "The character image (portrait) whose perspective is traced"}),
            "work_canvas": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO",),
            "reach": ("FLOAT", {"default": 0.35, "min": 0.05, "max": 1.0, "step": 0.05,
                                "tooltip": "How far edges and rays reach into the padding (share of the "
                                           "padding) before they have faded out"}),
            "min_length": ("FLOAT", {"default": 0.04, "min": 0.01, "max": 0.3, "step": 0.01,
                                     "tooltip": "Shortest edge used (share of the image diagonal)"}),
            "rays": ("INT", {"default": 12, "min": 0, "max": 32, "tooltip":
                "Faint perspective rays from the vanishing point drawn through the padding (0 = none)"}),
        }, "optional": {
            "perspective": ("PERSPECTIVE", {"tooltip": "Vanishing point from the Depth Guide (set it there)"}),
            "depth": ("IMAGE", {"tooltip": "Depth of the portrait (Depth Guide's portrait_depth): edges on the "
                                           "character are ignored"}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE")
    RETURN_NAMES = ("line_guide", "preview")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, work_canvas, reframe_info, reach, min_length, rays=12, perspective=None, depth=None):
        import numpy as np
        from .geometry import rect_px
        _, H, W, _ = work_canvas.shape
        box = rect_px(reframe_info["rect"], W, H)
        arr = (image[0, ..., :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
        dep = depth[0, ..., :3].float().mean(-1).cpu() if depth is not None else None
        if perspective is None or tuple(perspective.get("box", box)) != tuple(box):
            perspective = estimate_vanishing_point(arr, box, dep, min_length)
        vp = perspective["vp"]
        if perspective.get("walls"):            # rooms / streets: straight edges carry on across the padding
            reach = max(reach, 0.9)
        g, prev, info = perspective_lines(arr, box, W, H, vp, reach, min_length, dep, rays)
        print(f"[CharacterReframe] perspective lines: vanishing point ({(vp[0] - box[0]) / (box[2] - box[0]):.2f}, "
              f"{(vp[1] - box[1]) / (box[3] - box[1]):.2f}) from {perspective['source']}; {info}")
        canvas = (work_canvas[0, ..., :3].cpu().numpy() * 255).astype(np.float32) * 0.35
        lit = prev.any(-1, keepdims=True)
        prev = np.where(lit, prev, canvas).astype(np.uint8)
        g = torch.from_numpy(g).view(1, H, W, 1).expand(1, H, W, 3).contiguous().to(work_canvas.dtype)
        return (g, torch.from_numpy(prev.astype(np.float32) / 255)[None].to(work_canvas.dtype))


def perspective_fill(canvas, box, vp, fg=None, blur_frac=0.06, strip=0.25, edge_frac=0.06):
    """Content guide for the padding, as if the camera saw a wider stretch of the same place.
    Each height of the picture carries on sideways at its own level: the ceiling band stays ceiling, the
    wall / far band stays wall, the floor band stays floor (a floor or ceiling seen straight on keeps the
    same distance along a row, so it continues level). The colour of a row is taken from the background of
    the outer `strip` of the picture on that side (the character, fg [h,w] bool, painted out and ignored);
    above and below the picture the columns carry on the same way. Right at the picture's edge the edge
    itself continues (over `edge_frac` of the picture height) so there is no break, then it settles into
    the bands. Blurred along the bands (sideways) much more than across them, so ceiling / wall / floor
    lines stay where they are. canvas [H,W,3] float numpy 0..1, picture at box; vp canvas px (used to
    keep the horizon band in place). -> [H,W,3] float numpy."""
    import cv2
    import numpy as np
    H, W = canvas.shape[:2]
    x0, y0, x1, y1 = box
    h, w = y1 - y0, x1 - x0
    pic = canvas[y0:y1, x0:x1].astype(np.float32)
    bg = np.ones((h, w), bool) if fg is None else ~fg
    if fg is not None and fg.any():                       # paint the character out
        s = 512 / max(h, w)
        sw, sh = max(8, round(w * s)), max(8, round(h * s))
        small = (cv2.resize(pic, (sw, sh), interpolation=cv2.INTER_AREA) * 255).astype(np.uint8)
        m = cv2.resize(fg.astype(np.uint8) * 255, (sw, sh), interpolation=cv2.INTER_NEAREST)
        m = cv2.dilate(m, np.ones((7, 7), np.uint8))
        filled = cv2.inpaint(small, m, 9, cv2.INPAINT_TELEA).astype(np.float32) / 255
        big = cv2.resize(filled, (w, h), interpolation=cv2.INTER_LINEAR)
        mb = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)[..., None] / 255.0
        pic = pic * (1 - mb) + big * mb

    def band_colours(region, mask, axis):
        """Per row (axis=1) or column (axis=0): mean of the background pixels after dropping the darkest
        and brightest 20 % (a lamp, a shadow), falling back to all pixels; smoothed a little along."""
        lum = region.mean(-1)
        n = region.shape[1 - axis]
        out = np.zeros((n, 3), np.float32)
        for i in range(n):
            r = region[i] if axis == 1 else region[:, i]
            l = lum[i] if axis == 1 else lum[:, i]
            mk = mask[i] if axis == 1 else mask[:, i]
            if mk.sum() < 3:
                mk = np.ones_like(mk)
            lo, hi = np.quantile(l[mk], [0.2, 0.8])
            sel = mk & (l >= lo) & (l <= hi)
            out[i] = r[sel].mean(0) if sel.any() else r[mk].mean(0)
        k = max(1, int(0.01 * n)) * 2 + 1
        return cv2.GaussianBlur(out[:, None, :], (1, k), 0)[:, 0, :]

    sp = max(4, int(strip * w))
    left = band_colours(pic[:, :sp], bg[:, :sp], 1)            # [h,3]
    right = band_colours(pic[:, -sp:], bg[:, -sp:], 1)
    spv = max(4, int(strip * 0.6 * h))
    top = band_colours(pic[:spv], bg[:spv], 0)                 # [w,3]
    bottom = band_colours(pic[-spv:], bg[-spv:], 0)

    out = np.zeros((H, W, 3), np.float32)
    out[y0:y1, x0:x1] = pic
    yy = np.clip(np.arange(H) - y0, 0, h - 1)
    xx = np.clip(np.arange(W) - x0, 0, w - 1)
    # bands: sides by row, top / bottom by column; padding corners from the nearest band end
    L = left[yy][:, None, :]
    R = right[yy][:, None, :]
    T = top[xx][None, :, :]
    B = bottom[xx][None, :, :]
    Y, X = np.mgrid[0:H, 0:W]
    dl, dr = (x0 - X).clip(0), (X - (x1 - 1)).clip(0)
    dt, db = (y0 - Y).clip(0), (Y - (y1 - 1)).clip(0)
    side = np.where((X < x0)[..., None], L, R)
    vert = np.where((Y < y0)[..., None], T, B)
    ds, dv = np.maximum(dl, dr).astype(np.float32), np.maximum(dt, db).astype(np.float32)
    wv = (dv / np.maximum(ds + dv, 1e-6))[..., None]          # corners: mix by which edge is nearer
    band = side * (1 - wv) + vert * wv
    band = np.where(((ds > 0) & (dv == 0))[..., None], side, np.where(((dv > 0) & (ds == 0))[..., None], vert, band))
    # right at the edge: the edge itself carries on, settling into the bands
    edge = pic[yy][:, xx]
    a = np.clip(np.maximum(ds, dv) / max(1.0, edge_frac * h), 0, 1)[..., None]
    res = edge * (1 - a) + band * a
    # blur along the bands much more than across them
    sig = max(1.0, blur_frac * h)
    sides = cv2.GaussianBlur(res, (0, 0), sigmaX=sig, sigmaY=max(1.0, sig * 0.15))
    tb = cv2.GaussianBlur(res, (0, 0), sigmaX=max(1.0, sig * 0.15), sigmaY=sig)
    res = np.where((dv > ds)[..., None], tb, sides)
    res = cv2.GaussianBlur(res, (0, 0), max(1.0, 0.004 * h))
    res[y0:y1, x0:x1] = canvas[y0:y1, x0:x1]
    return res


class CharacterReframePerspectiveFill:
    """Content guide for the Windowed Outpaint: the padding prefilled with the scene carried outward, every
    height at its own level (ceiling stays ceiling, wall stays wall, floor stays floor), the character
    painted out, blurred along the bands. The outpaint then
    redraws it at fill_denoise instead of from pure noise, so the new parts keep the scene's colours,
    materials and layout instead of inventing a different place in every window."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "work_canvas": ("IMAGE",),
            "reframe_info": ("REFRAME_INFO",),
            "perspective": ("PERSPECTIVE", {"tooltip": "Vanishing point from the Depth Guide"}),
            "blur": ("FLOAT", {"default": 0.06, "min": 0.0, "max": 0.3, "step": 0.01, "tooltip":
                "How soft the guide gets towards the canvas border (share of the picture height): softer = only "
                "colours and big shapes, sharper = more of the stretched picture shows through"}),
        }, "optional": {
            "depth": ("IMAGE", {"tooltip": "Depth of the portrait (Depth Guide's portrait_depth): the character "
                                           "is painted out before the scene is carried outward"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("fill_guide",)
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, work_canvas, reframe_info, perspective, blur, depth=None):
        import numpy as np
        from .geometry import rect_px
        _, H, W, _ = work_canvas.shape
        box = rect_px(reframe_info["rect"], W, H)
        fg = None
        if depth is not None:
            d = depth[0, ..., :3].float().mean(-1).cpu()
            d = torch.nn.functional.interpolate(d[None, None], size=(box[3] - box[1], box[2] - box[0]),
                                                mode="bilinear", align_corners=False)[0, 0].numpy()
            fg = _foreground_mask(d)
        cv = work_canvas[0, ..., :3].float().cpu().numpy()
        res = perspective_fill(cv, box, perspective["vp"], fg, blur)
        print("[CharacterReframe] perspective fill: ceiling / wall / floor bands carried outward"
              + (", character painted out" if fg is not None else ""))
        return (torch.from_numpy(res)[None].to(work_canvas.dtype),)


NODE_CLASS_MAPPINGS = {
    "CharacterReframeOutpaintWindows": CharacterReframeOutpaintWindows,
    "CharacterReframeUpscaleToFit": CharacterReframeUpscaleToFit,
    "CharacterReframeBackgroundPeople": CharacterReframeBackgroundPeople,
    "CharacterReframeDepthGuide": CharacterReframeDepthGuide,
    "CharacterReframePerspectiveLines": CharacterReframePerspectiveLines,
    "CharacterReframePerspectiveFill": CharacterReframePerspectiveFill,
    "CharacterReframeResample": CharacterReframeResample,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterReframeOutpaintWindows": "Character Reframe: Windowed Outpaint (SDXL-sized windows)",
    "CharacterReframeUpscaleToFit": "Character Reframe: Upscale Only If Needed",
    "CharacterReframeBackgroundPeople": "Character Reframe: Background People Only",
    "CharacterReframeDepthGuide": "Character Reframe: Depth Guide (extend depth into the padding)",
    "CharacterReframePerspectiveLines": "Character Reframe: Perspective Lines (continue edges to their vanishing points)",
    "CharacterReframePerspectiveFill": "Character Reframe: Perspective Fill (content guide for the padding)",
    "CharacterReframeResample": "Character Reframe: Resample (low noise, removes banding)",
}
