"""Florence caption of the finished still -> Wan animation prompt.

Wan image-to-video follows a prompt that says what is in the picture AND what moves. The caption gives
the first part; motion cues are picked from what the caption mentions (water ripples, leaves sway,
hair moves, people breathe). Your own ANIMATION PROMPT always comes first.
"""
import re

try:
    from .scene_text import _LAYOUT_PHRASE
except ImportError:                      # plain import when tested outside ComfyUI
    from scene_text import _LAYOUT_PHRASE

_WORD = re.compile(r"[a-z]+")

# (words that trigger it, motion cue). Order = order in the prompt.
MOTION_CUES = [
    ({"woman", "women", "girl", "girls", "man", "men", "person", "people", "elf", "elves", "character",
      "characters", "she", "he", "they", "lady", "ladies", "female", "male", "figure"},
     "the characters breathe gently and blink naturally, with small natural body movement"),
    ({"hair", "ponytail", "braid", "braids", "ribbon", "ribbons", "scarf", "cape", "dress", "skirt", "cloak"},
     "hair and loose fabric move softly in the breeze"),
    ({"water", "river", "lake", "sea", "ocean", "pond", "stream", "waves", "wave", "pool", "creek", "shore",
      "waterfall"},
     "the water ripples and shimmers, with gentle flowing movement"),
    ({"tree", "trees", "forest", "leaves", "leaf", "grass", "foliage", "plants", "plant", "flowers", "flower",
      "bushes", "bush", "branches", "woodland", "jungle", "meadow", "field", "palm"},
     "leaves, grass and branches sway softly in a light breeze"),
    ({"cloud", "clouds", "sky"}, "clouds drift slowly across the sky"),
    ({"sun", "sunlight", "sunbeams", "light", "rays", "shadows", "dappled"},
     "dappled light and shadows shift subtly"),
    ({"fire", "flame", "flames", "candle", "candles", "campfire", "fireplace", "torch", "lantern", "lanterns"},
     "flames flicker and glow"),
    ({"rain", "raining", "rainy"}, "rain falls steadily"),
    ({"snow", "snowing", "snowflakes"}, "snowflakes fall gently"),
    ({"steam", "smoke", "mist", "fog", "foggy", "misty"}, "mist and steam drift slowly"),
    ({"petals", "blossoms", "sakura", "butterflies", "butterfly", "fireflies", "particles", "sparkles"},
     "small particles float gently through the air"),
    ({"city", "neon", "lights", "street", "cars", "traffic"}, "distant lights twinkle softly"),
]
LOOP_TAIL = "static camera, fixed shot, continuous natural motion throughout, smooth seamless loop"
# used when the movement / animation prompt is left blank
DEFAULT_MOTION = ("lively natural motion, she shifts her weight and sways her hips, moves her shoulders and arms "
                  "naturally, tilts her head slightly, breathes visibly, her hair and clothing swing and flow with her "
                  "movement and in the breeze, lively ambient movement in the background")


def _clean_caption(caption):
    c = (caption or "").replace("</s>", " ").replace("<s>", " ").replace("\ufeff", "")
    c = re.sub(r"\s+", " ", c).strip()
    # Florence lead-ins add nothing for a video model
    c = re.sub(r"^(?:a|an|the)? ?(?:vibrant|detailed|colorful|beautiful|high[- ]quality|digital|anime[- ]style|"
               r"and|,| )*(?:digital )?(?:illustration|image|picture|artwork|drawing|painting|photo(?:graph)?)"
               r"(?: from [a-z ]*?angle)?,?\s*(?:depicting|showing|of|that shows|featuring)?\s*", "", c, flags=re.I)
    c = _LAYOUT_PHRASE.sub("", c)                      # "on the left side of the image" etc.
    c = re.sub(r"\s+([,.])", r"\1", re.sub(r"(?:^|(?<=[.!?]))\s*,\s*", " ", c))
    c = re.sub(r",\s*(while|and|but)\s*,", r", \1", c)        # ", while, another" after a removed phrase
    c = re.sub(r"\s{2,}", " ", c).strip(" ,")
    return c[:1].upper() + c[1:] if c else c


def motion_cues(caption):
    words = set(_WORD.findall((caption or "").lower()))
    return [cue for trig, cue in MOTION_CUES if words & trig]


MODES = ["animation prompt + scene + motion cues", "animation prompt + motion cues", "animation prompt only",
         "scene + motion cues only"]


def build_motion_prompt(caption, user_prompt, mode=MODES[0], max_caption_chars=900):
    user = (user_prompt or "").strip().strip(",. ") or DEFAULT_MOTION
    scene = _clean_caption(caption)[:max_caption_chars].rsplit(" ", 1)[0] if len(_clean_caption(caption)) > max_caption_chars \
        else _clean_caption(caption)
    cues = motion_cues(caption)
    if mode == "animation prompt only":
        parts = [user]
    elif mode == "animation prompt + motion cues":
        parts = [user] + cues
    elif mode == "scene + motion cues only":
        parts = [scene.rstrip(". ")] + cues
    else:
        parts = [user, scene.rstrip(". ")] + cues
    parts.append(LOOP_TAIL)
    return ". ".join(p for p in parts if p) + "."


class CharacterReframeMotionPrompt:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "caption": ("STRING", {"forceInput": True}),
            "animation_prompt": ("STRING", {"forceInput": True, "tooltip":
                "Movement prompt: what should move. Blank = default lively motion (weight shifts, hip sway, head "
                "tilts, breathing, hair and clothes swinging, background movement)"}),
            "mode": (MODES, {"default": MODES[0]}),
            "max_caption_chars": ("INT", {"default": 900, "min": 0, "max": 4000,
                                          "tooltip": "Long captions are cut at a word boundary"}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("prompt", "motion_cues")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, caption, animation_prompt, mode, max_caption_chars):
        p = build_motion_prompt(caption, animation_prompt, mode, max_caption_chars)
        print(f"[CharacterReframe] animation prompt: {p[:300]}{'...' if len(p) > 300 else ''}")
        return (p, "; ".join(motion_cues(caption)))


NODE_CLASS_MAPPINGS = {"CharacterReframeMotionPrompt": CharacterReframeMotionPrompt}
NODE_DISPLAY_NAME_MAPPINGS = {"CharacterReframeMotionPrompt": "Character Reframe: Animation Prompt from Caption"}
