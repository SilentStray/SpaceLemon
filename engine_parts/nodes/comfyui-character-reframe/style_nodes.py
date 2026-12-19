"""Photo / anime style switch: one widget picks checkpoint, upscaler, prompt tags and animation frame rate."""

PHOTO_SCENE = ("same location, seamless continuation of the scene, detailed background, photorealistic, "
               "sharp focus, consistent lighting and perspective")
ANIME_SCENE = ("same location, seamless continuation of the scene, detailed anime background, anime coloring, "
               "clean lineart, consistent lighting and perspective")


class CharacterReframeStyleSwitch:
    """style = photo | anime. Every model input is lazy, so only the chosen checkpoint and upscaler load.

    Outputs feed the whole workflow: model / clip / vae (instead of the checkpoint loader), the upscale model,
    style tags appended to the positive and negative prompts, the outpaint continuation tags, and the
    animation frame-rate settings (anime: no interpolation, 16 fps - closer to hand-drawn timing).
    """

    STYLES = ["photo", "anime"]

    @classmethod
    def INPUT_TYPES(cls):
        lazy = {"lazy": True}
        ml = {"multiline": True}
        return {"required": {
            "style": (cls.STYLES, {"default": "photo"}),
            "photo_model": ("MODEL", lazy), "photo_clip": ("CLIP", lazy), "photo_vae": ("VAE", lazy),
            "anime_model": ("MODEL", lazy), "anime_clip": ("CLIP", lazy), "anime_vae": ("VAE", lazy),
            "photo_upscaler": ("UPSCALE_MODEL", lazy), "anime_upscaler": ("UPSCALE_MODEL", lazy),
            "photo_positive_tags": ("STRING", {**ml, "default": ""}),
            "photo_negative_tags": ("STRING", {**ml, "default": "cartoon, anime, illustration, drawing"}),
            "anime_positive_tags": ("STRING", {**ml, "default": "anime, anime coloring, masterpiece, best quality, "
                                                                "very aesthetic, absurdres"}),
            "anime_negative_tags": ("STRING", {**ml, "default": "photo, realistic, photorealistic, 3d, render"}),
            "photo_outpaint_tags": ("STRING", {**ml, "default": PHOTO_SCENE}),
            "anime_outpaint_tags": ("STRING", {**ml, "default": ANIME_SCENE}),
            "photo_frame_multiplier": ("INT", {"default": 2, "min": 1, "max": 4,
                                               "tooltip": "RIFE multiplier in photo mode (2 = 32 fps smooth)"}),
            "anime_frame_multiplier": ("INT", {"default": 1, "min": 1, "max": 4,
                                               "tooltip": "RIFE multiplier in anime mode (1 = 16 fps, hand-drawn feel)"}),
        }}

    RETURN_TYPES = ("MODEL", "CLIP", "VAE", "UPSCALE_MODEL", "STRING", "STRING", "STRING", "INT", "FLOAT")
    RETURN_NAMES = ("model", "clip", "vae", "upscale_model", "positive_tags", "negative_tags", "outpaint_tags",
                    "frame_multiplier", "video_fps")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    @staticmethod
    def _keys(style):
        p = "anime" if style == "anime" else "photo"
        return [f"{p}_model", f"{p}_clip", f"{p}_vae", f"{p}_upscaler"]

    def check_lazy_status(self, style, **kw):
        return [k for k in self._keys(style) if kw.get(k) is None]

    def run(self, style, **kw):
        p = "anime" if style == "anime" else "photo"
        mult = int(kw[f"{p}_frame_multiplier"])
        return (kw[f"{p}_model"], kw[f"{p}_clip"], kw[f"{p}_vae"], kw[f"{p}_upscaler"],
                kw[f"{p}_positive_tags"], kw[f"{p}_negative_tags"], kw[f"{p}_outpaint_tags"],
                mult, 16.0 * mult)


NODE_CLASS_MAPPINGS = {"CharacterReframeStyleSwitch": CharacterReframeStyleSwitch}
NODE_DISPLAY_NAME_MAPPINGS = {"CharacterReframeStyleSwitch": "Character Reframe: Photo / Anime Style Switch"}
