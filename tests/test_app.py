"""Checks that need no graphics card, no model files and no engine. Run: python -m unittest discover tests -v"""
import asyncio
import base64
import copy
import hashlib
import random
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile
from unittest.mock import patch
from urllib.parse import urlsplit

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["STUDIO_DATA"] = os.path.join(TMP.name, "data")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HOME, "app"))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
import animate  # noqa: E402
import care  # noqa: E402
import card  # noqa: E402
import clips  # noqa: E402
import duo  # noqa: E402
import rename  # noqa: E402
import renew  # noqa: E402
import around  # noqa: E402
import blend  # noqa: E402
import group  # noqa: E402
import detail  # noqa: E402
import face  # noqa: E402
import gaps  # noqa: E402
import main  # noqa: E402
import mix  # noqa: E402
import packs  # noqa: E402
import pick  # noqa: E402
import parts  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402
import style  # noqa: E402
import timing  # noqa: E402
import upgrade  # noqa: E402
import vision  # noqa: E402
import wall  # noqa: E402
import wardrobe  # noqa: E402
import wear  # noqa: E402


class CharacterAppearance(unittest.TestCase):
    def test_fields_replace_competing_tags_and_preserve_weighted_groups(self):
        skin = store.appearance_options({"skin_tone": "light brown", "undertone": "warm golden"})
        text, negative = store.final_prompt(
            "adult Black woman, (pale skin, tightly coiled hair:1.2), amber eyes",
            "adult woman, {prompt}, ((dark_skin:1.3), cool pink undertones, plum hat:1.1)",
            "(light brown skin, blurry:1.1)",
            skin,
        )
        self.assertIn("(light brown skin:1.25), (warm golden undertones:1.15)", text)
        self.assertIn("(tightly coiled hair:1.2)", text)
        self.assertIn("(plum hat:1.1)", text)
        for conflict in ("pale skin", "dark skin", "cool pink undertones"):
            self.assertNotIn(conflict, text)
        self.assertNotIn("light brown skin", negative)
        self.assertIn("(blurry:1.1)", negative)

    def test_blank_fields_preserve_existing_prompts(self):
        args = ("adult woman, pale skin", "adult woman, {prompt}", "warm golden undertones")
        self.assertEqual(store.final_prompt(*args), store.final_prompt(*args, store.appearance_options({})))

    def test_profile_round_trip_and_clearing(self):
        skin = {"skin_tone": "light brown", "undertone": "warm golden"}
        path = store._people_file(store.current()["id"])
        store.write_json(path, {"skin": {"amaravale": skin, "someoneelse": {"skin_tone": "olive"}}})
        self.assertEqual(skin, store.character_appearance("Amara_Vale"))
        updated = store.appearance_options({**skin, "bust_size": "small breasts"})
        store.save_character_appearance("Amara Vale", updated)
        self.assertEqual(updated, store.character_appearance("Amara Vale"))
        self.assertEqual({"skin_tone": "olive"}, store.character_appearance("Someone Else"))
        store.save_character_appearance("Amara Vale", store.appearance_options({}))
        self.assertEqual(store.appearance_options({}), store.character_appearance("Amara Vale"))

    def test_selected_bust_size_replaces_weighted_preset_tags(self):
        args = ("adult woman, (gigantic breasts, black hair:1.2)",
                "adult woman, {prompt}, (busty, green coat:1.1)",
                "(small breasts, blurry:1.1)")
        for size in store.APPEARANCE_OPTIONS["bust_size"]:
            with self.subTest(size=size):
                full, negative = store.final_prompt(*args, store.appearance_options({"bust_size": size}))
                self.assertIn(f"({size}:1.3)", full)
                self.assertNotIn("busty", full)
                self.assertIn("(black hair:1.2)", full)
                self.assertIn("(green coat:1.1)", full)
                self.assertIn("(blurry:1.1)", negative)
                self.assertNotIn(size, negative)
                if size != "gigantic breasts":
                    self.assertNotIn("gigantic breasts", full)

    def test_bust_size_does_not_affect_face_reference(self):
        appearance = store.appearance_options({"skin_tone": "light brown", "bust_size": "small breasts"})
        portrait = face.first("black hair, medium breasts", 42, appearance)
        self.assertIn("(light brown skin:1.25)", portrait["prompt"])
        self.assertNotIn("breasts", portrait["prompt"])
        self.assertNotIn("cel shading", portrait["prompt"])

    def test_finish_detailers_keep_skin_tone_and_undertone(self):
        graph = store.read_json(os.path.join(HOME, "app", "graph.json"), {})
        rows = detail.built_in(graph)
        job = {
            "prompt": "black hair, smile",
            "seed": 42,
            "skin_tone": "deep brown",
            "undertone": "warm golden",
            "bust_size": "small breasts",
            "full_negative": "bad quality, worst aesthetic, normal quality, oldest, very displeasing, (close-up, upper body:1.2), cropped legs",
        }
        with unittest.mock.patch.object(detail, "files", return_value=[r["model"] for r in rows]):
            detail.apply(graph, job, rows)
        for node_id in ("49", "50", "55"):
            added = graph[node_id]["inputs"]["always_add"]
            neg = graph[node_id]["inputs"]["negative"]
            self.assertIn("(deep brown skin:1.25)", added)
            self.assertIn("(warm golden undertones:1.15)", added)
            self.assertNotIn("breasts", added)
            self.assertIn("worst aesthetic", neg)
            self.assertIn("very displeasing", neg)
            self.assertNotIn("close-up", neg)
            self.assertNotIn("cropped legs", neg)

    def test_batch_uses_each_saved_bust_size_in_multiple_themes_and_seeds(self):
        async def check(folder):
            library, prompts = os.path.join(folder, "library"), os.path.join(folder, "prompts")
            os.makedirs(library)
            people = os.path.join(prompts, "characters")
            os.makedirs(people)
            with open(os.path.join(people, "fantasy.txt"), "w", encoding="utf-8") as file:
                file.write("--- CHARACTERS ---\nAmara Vale | black hair, huge breasts\nRowan Moss | auburn hair, gigantic breasts\n")
            expected = {"Amara Vale": "small breasts", "Rowan Moss": "medium breasts"}
            themes = ("fantasy", "cyberpunk")
            os.makedirs(os.path.join(folder, "data"))
            store.write_json(os.path.join(folder, "data", "settings.json"), {"library": library, "prompts": prompts})
            rendered_graphs = {}

            async def capture(path, payload):
                self.assertEqual("/prompt", path)
                identifier = str(len(rendered_graphs))
                rendered_graphs[identifier] = payload["prompt"]
                return 200, {"prompt_id": identifier}

            engine = copy.copy(main.E)
            engine.jobs, engine.frames, engine.ready, engine.post = {}, {}, True, capture
            with (
                patch.object(store, "DATA", os.path.join(folder, "data")),
                patch.object(main.eng, "DRAFTS", os.path.join(folder, "drafts")),
                patch.object(mix, "_last", (None, None)),
                patch.object(mix, "_looked", -9.0),
                patch.object(store, "models", return_value=[store.DEFAULT_MODEL]),
                patch.object(parts, "need", return_value=None),
            ):
                for name, size in expected.items():
                    store.save_character_appearance(name, store.appearance_options({"bust_size": size}))
                jobs = await engine.generate({
                    "people": list(expected), "themes": list(themes), "ratings": ["sfw"],
                    "count": 2, "seed": 71042, "face": "off", "clothes": False,
                    "review": True, "extra": "(gigantic breasts, gold necklace:1.15)",
                })
                seen = set()
                for key in jobs:
                    job = engine.jobs[key]
                    size = expected[job["title"]]
                    graph = rendered_graphs[job["prompt_id"]]
                    positive = graph["10"]["inputs"]["text"]
                    self.assertEqual(size, job["bust_size"])
                    self.assertIn(f"({size}:1.3)", positive)
                    self.assertIn("gold necklace", positive)
                    self.assertNotIn("huge breasts", positive)
                    self.assertNotIn("gigantic breasts", positive)
                    seen.add((job["title"], job["theme"], graph["13"]["inputs"]["seed"]))
                self.assertEqual(8, len(jobs))
                self.assertEqual({(name, theme, seed) for name in expected for theme in themes for seed in (71042, 71043)}, seen)

        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(check(folder))


class Content(unittest.TestCase):
    """What comes with the app."""

    def test_example_library(self):
        rows = {x["id"]: x for x in store.libraries()}
        self.assertIn("example", rows)
        pics = [os.path.relpath(os.path.join(d, f), rows["example"]["path"]).split(os.sep) for d, _, fs in os.walk(rows["example"]["path"]) for f in fs]
        self.assertEqual(len({p[1] for p in pics}), 10)
        for p in pics:
            self.assertEqual(p[2], "sfw")
            self.assertNotIn("sexy", p[0])

    def test_release_notes_are_about_this_version(self):
        read = lambda f: open(os.path.join(HOME, f), encoding="utf8")
        with read("VERSION") as v, read("RELEASE_NOTES.md") as n:
            self.assertIn(f"SpaceLemon-Studio-{v.read().strip()}.zip", n.read())

    def test_a_man_gets_the_face_of_a_man(self):
        with open(os.path.join(HOME, "app", "graph.json"), encoding="utf8") as f:
            graph = json.load(f)
        rows = detail.load(graph)
        own = dict(rows[0], id="0123456789ab", name="Breasts", built_in=False, own=True, prompt="detailed breasts")

        def work(prompt):
            g = copy.deepcopy(graph)
            for n in ("49", "50", "55"):
                g[n]["inputs"]["prompt"] = prompt
            with mock.patch.object(detail, "files", lambda: [r["model"] for r in rows]):
                return g, detail.apply(g, {"prompt": prompt, "seed": 1}, rows + [own])
        g, steps = work("adult man, male focus, grey hair, (blue eyes:1.2), stubble, thick_eyebrows, red jacket, holding cane")
        face, avoid = (g[g["25"]["inputs"][k][0]]["inputs"]["text"] for k in ("positive", "negative"))
        for word in ("1boy", "adult man", "masculine face", "grey hair", "blue eyes", "stubble", "thick eyebrows"):
            self.assertIn(word, face)
        for word in ("girl", "woman", "female", "beautiful", "jacket", "cane"):
            self.assertNotIn(word, face)
        self.assertIn("feminine face", avoid)
        self.assertIn("childlike", avoid)
        self.assertIn("holding cane", g["55"]["inputs"]["text"])
        self.assertEqual([x[0] for x in steps.values()], ["Face", "Eyes", "Hands"])
        self.assertEqual(work("adult man, from behind")[0]["25"]["inputs"]["bbox_threshold"], 1.0)
        g, steps = work("adult woman, red hair")
        self.assertEqual(g["49"]["class_type"], graph["49"]["class_type"])
        self.assertIn("Breasts", [x[0] for x in steps.values()])

    def test_white_between_the_hair_goes_and_shine_stays(self):
        im = Image.new("RGBA", (900, 2000))
        d = ImageDraw.Draw(im)
        d.rectangle((200, 900, 700, 1900), fill=(250, 250, 252, 255))  # white clothes
        d.ellipse((200, 100, 700, 900), fill=(150, 60, 40, 255), outline=(30, 15, 10, 255), width=8)
        d.ellipse((330, 380, 570, 700), fill=(240, 200, 180, 255))
        d.ellipse((225, 500, 275, 620), fill="white", outline=(30, 15, 10, 255), width=7)  # a gap, with its drawn line
        d.ellipse((430, 220, 480, 250), fill="white")  # shine: no line
        out = np.asarray(gaps.clean(im) or im) if gaps.find(im, (200, 130, 700, 630)) is None else None
        mask = gaps.find(im, (200, 130, 700, 630))
        self.assertIsNone(out)
        self.assertTrue(mask[560, 250])
        self.assertFalse(mask[235, 455])
        self.assertFalse(mask[900:].any())

    def test_white_in_loops_at_the_outline_goes_too(self):
        im = Image.new("RGBA", (900, 2000))
        d = ImageDraw.Draw(im)
        line = (110, 35, 10, 255)
        d.rectangle((300, 850, 600, 1900), fill=(40, 120, 130, 255))
        d.ellipse((200, 100, 700, 900), fill=(235, 130, 40, 255), outline=line, width=6)
        d.ellipse((330, 380, 570, 700), fill=(240, 200, 180, 255))
        d.ellipse((370, 470, 420, 500), fill="white", outline=(30, 15, 10, 255), width=5)  # an eye
        d.ellipse((165, 480, 225, 600), fill=(170, 80, 20, 255), outline=line, width=3)  # a thin strand in shadow
        d.ellipse((177, 492, 213, 588), fill="white", outline=line, width=3)
        d.ellipse((675, 480, 730, 595), fill=(170, 80, 20, 255), outline=line, width=3)
        d.ellipse((687, 492, 723, 588), fill=(250, 243, 222, 255), outline=line, width=3)  # the page, drawn a little darker
        mask = gaps.find(im, (200, 130, 700, 630))
        self.assertTrue(mask[540, 195])
        self.assertTrue(mask[540, 705])
        self.assertFalse(mask[485, 395])
        self.assertFalse(mask[900:].any())

    def test_hand_drawn_timing_keeps_the_length_and_holds_still_moments(self):
        with tempfile.TemporaryDirectory() as t:
            for part, first in (("part_1", 0), ("part_2", 16)):
                os.makedirs(os.path.join(t, part))
                pics = []
                for i in range(16):
                    im = Image.new("RGBA", (200, 200))
                    ImageDraw.Draw(im).rectangle((20 + max(0, first + i - 16) * 5, 50, 60 + max(0, first + i - 16) * 5, 150), fill=(200, 40, 40, 255))
                    pics.append(im)
                keep = timing.pick([np.asarray(x.convert("RGB")) for x in pics], "drawn")
                self.assertEqual(timing.pick([np.asarray(x.convert("RGB")) for x in pics], ""), list(range(16)))  # an even pace keeps every drawing
                for i in keep:
                    pics[i].save(os.path.join(t, part, f"{i:04}.png"))
                with open(os.path.join(t, part, "length.txt"), "w") as f:
                    f.write("16")
            p = os.path.join(t, "a.webp")
            n = timing.finish(t, ["part_1", "part_2"], p)
            stay = []
            with Image.open(p) as im:
                self.assertEqual(im.size[1], 117)  # cut to what is seen in any drawing, with a little room
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
                    stay.append(im.info["duration"])
            self.assertEqual(sum(stay), 2000)
            self.assertLess(n, 20)
            self.assertGreater(stay[0], stay[-3])  # the still start is held, the fast end is not

    def test_a_better_version_follows_and_one_movement_is_made_again(self):
        with tempfile.TemporaryDirectory() as t:
            pic = os.path.join(t, "p.png")
            Image.new("RGBA", (300, 700), (200, 40, 40, 255)).save(pic)
            j = {"id": "x", "old": "a", "prompt": "She waves.\nShe winks.", "adds": "", "rate": 16, "seconds": 3, "seed": 1, "loop": False, "quality": "quick"}
            with mock.patch.object(animate, "picture", return_value=pic):
                animate.graph(j, t, "up")
                self.assertEqual((j["seeds"], j["film"]), ([1, 2], ["part_1", "part_2"]))
                g, steps = animate.graph(one := {**j, "quality": "high", "follow": j["lay"]}, t, "up")
                again, _ = animate.graph({**j, "redo": {"part": 2, "line": "She bows.", "seed": 77, "name": "part_2_new"}}, t, "up")
            kinds = [x["class_type"] for x in g.values()]
            self.assertEqual((kinds.count("StudioFollow"), kinds.count("KSamplerAdvanced")), (2, 2))  # only the second model draws
            self.assertEqual(one["lay"]["page"], j["lay"]["page"])
            self.assertEqual(set(steps), set(g))
            for made in (g, again):  # every connection leads somewhere
                for x in made.values():
                    for v in x["inputs"].values():
                        if isinstance(v, list):
                            self.assertIn(v[0], made)
            self.assertEqual([x["inputs"]["name"] for x in again.values() if "skip_last" in x["inputs"]], ["part_2_new"])
            self.assertIn(77, [x["inputs"].get("noise_seed") for x in again.values()])

    def test_an_animation_as_a_video_or_gif(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(clips.export, "TO", t):
            p = os.path.join(t, "a.webp")
            a, b = Image.new("RGBA", (60, 120)), Image.new("RGBA", (60, 120))
            a.paste((255, 0, 0, 255), (10, 10, 40, 110)), b.paste((0, 0, 255, 255), (20, 10, 50, 110))
            a.save(p, "PNG", save_all=True, append_images=[b], duration=100, loop=0)
            with Image.open(clips.run(p, "Ann", {"kind": "gif", "height": "480", "back": ""})) as im:
                self.assertEqual((im.n_frames, im.height), (2, 480))
                self.assertEqual(im.convert("RGBA").getpixel((2, 2))[3], 0)
            self.assertRaises(store.Problem, clips.run, p, "Ann", {"kind": "gif", "height": "480", "back": "red"})

    def test_only_a_release_of_this_app_is_installed(self):
        good = "https://github.com/edgeofsanity76/SpaceLemon/releases/download/v1.4.0/SpaceLemon-Studio-1.4.0.zip"
        self.assertTrue(renew.allowed(good))
        for x in (good.replace("edgeofsanity76", "someone"), good.replace("https", "http"), "http://127.0.0.1:1/a.zip", good + "?x=1"):
            self.assertFalse(renew.allowed(x))
        self.assertGreater(renew.number("1.10.0"), renew.number("1.9.2"))

    def test_backup_collections_and_removed_pictures(self):
        with tempfile.TemporaryDirectory() as t:
            lib = store.settings()["library"]
            p = os.path.join(lib, "zz", "Back Up", "sfw", "a.png")
            os.makedirs(os.path.dirname(p))
            Image.new("RGBA", (9, 9), (1, 2, 3, 255)).save(p)
            rel = "zz/Back Up/sfw/a.png"
            try:
                care.collect("Pack", [rel], True)
                self.assertEqual(care.collections()["Pack"], [rel])
                store.moved(rel, "zz/b.png")
                self.assertEqual(care.collections()["Pack"], ["zz/b.png"])
                care.drop_collection("Pack")
                care.backup(t)
                self.assertFalse(care.NOW["error"])
                self.assertEqual(care.look(t)["missing"], 0)
                self.assertRaises(store.Problem, care._place, lib)  # not inside what is copied
                store.remove(rel)
                gone = [x for x in care.removed() if x["name"] == "Back Up"]
                self.assertEqual(len(gone), 1)
                self.assertEqual(care.look(t)["missing"], 1)
                care.bring_back(t, False)
                self.assertTrue(os.path.isfile(p))
                self.assertRaises(store.Problem, care.clear, "library")
            finally:
                shutil.rmtree(os.path.join(lib, "zz"), ignore_errors=True)

    def test_sequences_and_quality_of_an_animation(self):
        self.assertEqual(animate.parts("She waves.\n\n She winks. "), ["She waves.", "She winks."])
        self.assertRaises(store.Problem, animate.parts, "\n".join(["She waves."] * 5))
        self.assertRaises(store.Problem, animate.parts, " \n ")
        self.assertRaises(store.Problem, animate.parts, "She waves.\nA schoolgirl winks.")
        with tempfile.TemporaryDirectory() as t:
            pic = os.path.join(t, "p.png")
            Image.new("RGBA", (300, 700), (200, 40, 40, 255)).save(pic)
            j = {"id": "x", "old": "a", "prompt": "She waves.\nShe winks.", "adds": "", "rate": 16, "seconds": 3, "seed": 1, "loop": False}
            with mock.patch.object(animate, "picture", return_value=pic):
                quick, _ = animate.graph({**j, "quality": "quick"}, t, "up")
                g, steps = animate.graph(one := {**j, "quality": "high"}, t, "up")
            self.assertEqual(one["film"], ["part_1", "part_2"])
            self.assertNotIn("StudioFaces", [x["class_type"] for x in quick.values()])
            self.assertEqual([x["class_type"] for x in g.values()].count("StudioFaces"), 2)
            self.assertIn("end_image", g["1012"]["inputs"])  # it leads back to the picture, where the next movement begins
            self.assertNotIn("end_image", g["2012"]["inputs"])
            with Image.open(os.path.join(t, "x_sharp.png")) as im:
                self.assertEqual(im.size, (1920, 3120))
            self.assertEqual(set(steps), set(g))
            self.assertLessEqual(max(a + b for _, a, b in steps.values()), animate.LAST[1] + .01)
            for x in g.values():  # every connection leads somewhere
                for v in x["inputs"].values():
                    if isinstance(v, list):
                        self.assertIn(v[0], g)

    def test_ready_made_animations_for_each_rating(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(animate.store, "settings", lambda: {"prompts": t}), mock.patch.object(animate.store, "known", lambda: ["sfw", "nsfw", "nsfw+", "nsfw++"]), mock.patch.object(animate.store, "ratings", lambda: ["sfw", "nsfw", "nsfw+", "nsfw++"]):
            with open(os.path.join(t, "animations.txt"), "w", encoding="utf8") as f:  # a list from before, with a line of the person's own
                f.write("[sfw] | My own PG words.\n[nsfw+] | My R words.\nWave | She waves.\nGiggle | She giggles.\nMy bow [nsfw] | She bows.\n")
            pg, r = [x["name"] for x in animate.presets("sfw")], [x["name"] for x in animate.presets("nsfw+")]
            self.assertIn("Peace sign", pg)
            self.assertNotIn("Hip sway", pg)
            self.assertIn("Hip sway", r)
            self.assertNotIn("Giggle", pg + r)  # the old ready-made ones are gone
            self.assertIn("My bow", [x["name"] for x in animate.presets("nsfw")])
            self.assertEqual((animate.adds("sfw"), animate.adds("nsfw+")), ("My own PG words.", "My R words."))
            for x in animate.presets():
                self.assertLessEqual(len(x["prompt"].split()), 16, x)
            animate.add_preset("Spin", "She spins round.", ["nsfw++"])
            self.assertIn("Spin", [x["name"] for x in animate.presets("nsfw++")])
            self.assertNotIn("Spin", [x["name"] for x in animate.presets("sfw")])
            with mock.patch.object(animate, "_item", lambda f: {"rating": "sfw"}):
                self.assertIn(animate.pick_one("x", {}), [x["prompt"] for x in animate.presets("sfw")])

    def test_close_up_goes_back_where_it_came_from(self):
        fake = {n: mock.MagicMock() for n in ("torch", "comfy", "comfy.model_management", "comfy.utils", "folder_paths")}
        with mock.patch.dict(sys.modules, fake):
            spec = importlib.util.spec_from_file_location("film", os.path.join(HOME, "app", "nodes", "studio_film", "__init__.py"))
            film = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(film)
        box = film.square([(100, 60, 50), (110, 64, 52), (400, 400, 300)], 640, 1040)  # the last one is a wrong find
        self.assertLess(box[2] * 640, 110)
        self.assertLess(box[0] * 640, 75)
        self.assertIsNone(film.square([], 640, 1040))
        y, x = np.mgrid[0:1040, 0:640]
        page = np.dstack([x / 640, y / 1040, (np.sin(x / 9) + 1) / 2]).astype(np.float32)
        self.assertLess(np.abs(film.paste(page, film.crop(page, box, 720), box) - page).max(), .04)
        # a hand that picked up a tint gets its own colour back; the face may have new colours
        skin, pink = (.85, .63, .5), (.95, .45, .55)
        one, a = np.full((200, 200, 3), skin, np.float32), np.ones((200, 200), np.float32)
        known, two = film.palette(one, a), one.copy()
        two[120:160, 20:60] = two[20:60, 80:120] = pink
        out = film.true_colours(two, a, known, (.3, 0, .4, .4))
        near = lambda p, q: float(np.abs(film.lab(p)[..., 1:] - film.lab(np.full_like(p, q))[..., 1:]).max())
        self.assertLess(near(out[135:145, 35:45], skin), 8)
        self.assertLess(near(out[35:45, 95:105], pink), 1)
        self.assertLess(np.abs(out[180:] - one[180:]).max(), .02)

    def test_wallpaper_keeps_the_picture(self):
        with tempfile.TemporaryDirectory() as t:
            im = Image.new("RGBA", (300, 600))
            ImageDraw.Draw(im).rectangle((50, 20, 250, 580), fill=(10, 200, 30, 255))
            page = around.lay(im, 1920, 1080, "full", .73)
            x0, y0, x1, y1 = page.getchannel("A").getbbox()
            self.assertAlmostEqual((x0 + x1) / 2 / 1920, .73, delta=.01)
            self.assertGreater(y1 - y0, 900)
            keep, hold, free = (Image.open(os.path.join(t, f)).convert("RGB") for f in around.save(im, t, "a", 1920, 1080, "full", .73, ""))
            mid = (x0 + x1) // 2, (y0 + y1) // 2
            self.assertEqual((keep.getpixel(mid), hold.getpixel(mid)[0], free.getpixel(mid)[0]), ((10, 200, 30), 255, 0))
            self.assertEqual((hold.getpixel((5, 5))[0], free.getpixel((5, 5))[0]), (0, 255))
            wide = around.lay(Image.new("RGB", (900, 1200), "red"), 2560, 1080, "thigh", .5).getchannel("A")  # with its own background: whole, and soft at the sides only
            self.assertEqual((wide.getpixel((1280, 0)), wide.getpixel((1280, 540)), wide.getpixel((100, 540))), (255, 255, 0))
            for p in (keep, hold, free):
                p.close()

    @staticmethod
    def figures(n):
        out = []
        for i in range(n):
            im = Image.new("RGBA", (260, 600))
            ImageDraw.Draw(im).rectangle((40, 10, 220, 590), fill=(20 * i + 5, 200, 30, 255))
            out.append(im)
        return out

    def test_a_group_fits_every_page(self):
        with mock.patch.object(group.heads, "where", lambda im: ((40, 0, 140, 100), .9)), mock.patch.object(group.gaps, "clean", lambda im: None):
            for n in (2, 5, 12):
                g = group.Group(self.figures(n))
                self.assertEqual(sum(len(r) for r in g.rows(3)), n)
                for w, h in ((1344, 768), (768, 1344), (1984, 576)):
                    page = g.lay(w, h, "full")
                    x0, y0, x1, y1 = page.getchannel("A").getbbox()
                    self.assertTrue(x0 > 0 and y0 > 0 and x1 < w and y1 < h, (n, w, h, page.getbbox()))
                    seen = {page.getpixel((x, y))[0] for x in range(0, w, 4) for y in range(0, h, 4) if page.getpixel((x, y))[3]}
                    self.assertTrue({20 * i + 5 for i in range(n)} <= seen, (n, w, h))  # nobody is hidden

    def test_a_group_is_nobodys_headshot(self):
        with tempfile.TemporaryDirectory() as t:
            src = os.path.join(t, "a.png")
            Image.new("RGBA", (40, 60)).save(src)
            lib = os.path.join(t, "lib")
            os.makedirs(lib)
            with mock.patch.object(store, "settings", lambda: {"library": lib, "ratings": []}), mock.patch.object(store, "known", lambda: ["sfw"]), \
                    mock.patch.object(store, "own", lambda f: os.path.join(t, f)):
                one = store.add_to_library(src, "Ann_Reed_sfw_western", "western", "sfw", {"prompt": "red hair"})
                two = store.add_to_library(src, "Ann_Reed_sfw_western", "western", "sfw", {"prompt": "red hair", "group": [{"f": one, "name": "Ann Reed"}]})
                os.utime(os.path.join(lib, *two.split("/")), (2e9, 2e9))
                self.assertEqual([x["f"] for x in store.library() if x.get("head")], [one])

    def test_a_group_is_painted_into_the_scene(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(group.heads, "where", lambda im: ((40, 0, 140, 100), .9)), \
                mock.patch.object(blend.face, "ready", lambda m: True), mock.patch.object(blend.face, "portrait", lambda im, to: None):
            j = {"id": "a", "w": 1920, "h": 1080, "shot": "full", "phase": "draft", "seed": 1, "model": "m", "full": "beach", "full_negative": "x", "empty": "beach", "prompt": "beach", "rating": "sfw",
                 "group": [{"f": str(i), "name": f"N{i}", "text": f"look{i}", "man": i == 1, "box": [0, 0, 1, 1], "pose": [[.5, .1 + .04 * k] for k in range(18)]} for i in range(3)]}
            os.makedirs(os.path.join(t, "a"))
            for im, p in zip(self.figures(3), group.who(j, t)):
                im.save(p)
            for phase in ("draft", "finish", "full"):
                g, steps = blend.graph(copy.deepcopy(main.eng.GRAPH), {**j, "phase": phase, "draft": "draft.png"}, t, t, blend.detail.load(main.eng.GRAPH), lambda x: x)
                for n, x in g.items():
                    for v in x["inputs"].values():
                        if isinstance(v, list) and len(v) == 2 and isinstance(v[1], int):
                            self.assertIn(v[0], g, (phase, n))
                texts = " | ".join(str(x["inputs"].get("text")) for x in g.values())
                if phase != "finish":  # by then everybody is in the picture
                    self.assertEqual([f"look{i}" in texts for i in range(3)], [True] * 3)
                    self.assertEqual(sum(s[0].startswith("Drawing N") for s in steps.values()), 3)
                    self.assertTrue(all(os.path.isfile(os.path.join(t, f"a_bones{i}.png")) for i in range(3)))

    def test_instructions_for_ideas(self):
        with mock.patch.object(vision.store, "settings", lambda: {"ideas": {"nsfw": "Only calm movements."}}), mock.patch.object(vision.store, "known", lambda: ["sfw", "nsfw"]), \
                mock.patch.object(animate, "suggest", lambda f, r: "An adult woman with red hair. She waves."), mock.patch.object(animate, "_item", lambda f: {"rating": f}):
            a, b = vision.choose("sfw", {"mouth": True, "seconds": 4}), vision.write("nsfw", {}, "She waves")
            self.assertTrue(vision.STANDARD["sfw"] in a and vision.STILL in a and "4 second clip" in a and "Follow this before" not in a)
            self.assertIn("Only calm movements.", vision.choose("sfw", {"rating": "nsfw"}))  # another rating for the animation than for the picture
            self.assertTrue("Only calm movements." in b and "Follow this before" in b and vision.STILL not in b and "She waves" in b)
            self.assertEqual(vision.looks("sfw"), "An adult woman with red hair.")
            self.assertRaises(store.Problem, vision.write, "sfw", {}, "A schoolgirl waves")
            self.assertRaises(store.Problem, vision.keep, {"rules": {"nsfw": "like a child"}})

    def test_ideas_from_a_picture_are_read(self):
        two = ["She throws the staff up high.", "She kneels down to the cat."]
        self.assertEqual(vision.actions('ok {"pose": "A mage", "actions": ["%s", "%s"]} bye' % tuple(two)), ("Pose: A mage.", two))
        self.assertEqual(vision.actions('{"pose": "A mage", "actions": ["%s", "%s", "She ' % tuple(two)), ("Pose: A mage.", two))  # cut short
        self.assertEqual(vision.actions('{"actions": ["A child runs up to her.", "%s"]}' % two[0])[1], two[:1])
        for bad in ("", "{}", '{"actions": []}', "[1]"):
            self.assertRaises(store.Problem, vision.actions, bad)
        who = "An adult woman with red hair."
        out = vision.written('{"main": "She throws the staff up high.", "end": "She catches it.", "follow": "Her hair flies up."', who)
        self.assertEqual(out, who + " She throws the staff up high. She catches it. Her hair flies up.")
        for bad in ("{}", '{"main": "She nods."}', '{"main": "She throws the staff up high and laughs like a child."}'):
            self.assertRaises(store.Problem, vision.written, bad, who)

    def test_a_group_goes_through_the_checks(self):
        with tempfile.TemporaryDirectory() as t:
            rows = []
            for i, (name, theme, rating) in enumerate((("Ann Reed", "western", "sfw"), ("Bea Holt", "pirate", "nsfw"), ("Cat Moor", "pirate", "sfw"))):
                self.figures(3)[i].save(os.path.join(t, f"{i}.png"))
                rows.append({"f": f"{i}.png", "name": name, "theme": theme, "rating": rating})
            Image.new("RGB", (50, 50)).save(os.path.join(t, "full.png"))
            rows.append({"f": "full.png", "name": "Dee Lane", "theme": "western", "rating": "sfw"})
            with mock.patch.object(store, "library", lambda: rows), mock.patch.object(store, "sticker_path", lambda f: os.path.join(t, f)):
                r = {"files": ["0.png", "1.png", "2.png"], "together": True, "width": 1920, "height": 1080, "scene": "beach", "count": 2}
                a = wall.jobs(r)
                self.assertEqual((len(a), a[0]["kind"], a[0]["theme"], a[0]["rating"], a[0]["title"]), (2, "wall", "pirate", "nsfw", "Ann Reed and 2 others"))
                b = wall.jobs({**r, "into": "scene", "shape": "portrait"})[0]
                self.assertEqual((b.get("kind"), b["title"], b["theme"], b["scene"], len(b["group"])), (None, "Ann Reed", "western", "beach", 3))
                for bad in (["0.png"], ["0.png", "full.png"]):
                    with self.assertRaises(store.Problem):
                        wall.jobs({**r, "files": bad})

    def test_prompts_cover_every_rating(self):
        for r in ("sfw", "nsfw"):
            self.assertTrue(os.path.isfile(os.path.join(HOME, "prompts", r, "rating.txt")), r)
        self.assertGreater(len(mix.data().people), 100)

    def test_characters_are_adults(self):
        """Words for young people may only stand where they are kept out: in the lists of what to avoid."""
        for d, _, fs in os.walk(os.path.join(HOME, "prompts")):
            for f in fs:
                with open(os.path.join(d, f), encoding="utf8") as h:
                    for n, line in enumerate(h, 1):
                        if store.YOUNG.search(line):
                            self.assertIn("(child, loli, shota, teen, aged down, childlike:1.4)", line, f"{f} line {n}")

    def test_nothing_private(self):
        bad = re.compile(r"[A-Z]:\\\\?Users\\\\?\w+|[\w.]+@(gmail|outlook|hotmail|yahoo)\.\w+", re.I)
        for top in ("app", "prompts", "tools", "engine_parts"):
            for d, _, fs in os.walk(os.path.join(HOME, top)):
                for f in fs:
                    if f.endswith((".py", ".cs", ".txt", ".json", ".md", ".xaml", ".ps1", ".js")):
                        with open(os.path.join(d, f), encoding="utf8", errors="replace") as h:
                            self.assertIsNone(bad.search(h.read()), os.path.join(d, f))


class Older(unittest.TestCase):
    """Libraries of an older version, and characters that get another name."""

    def setUp(self):
        self.was, self.dir = store.settings(), tempfile.mkdtemp(dir=TMP.name)
        self.lib, self.lists = os.path.join(self.dir, "library"), os.path.join(self.dir, "prompts")
        for f, text in {"characters/01_beach.txt": "--- CHARACTERS ---\nAnna O'Berg, lifeguard | (freckles), red hair, green eyes\nAnna O'Bergman | black hair, blue eyes\n",
                        "sfw/01_beach.txt": "--- OUTFITS ---\nAnna O'Berg | beach, (smile), standing, white shirt, blue shorts\nAnna O'Bergman | red dress\n", "themes/01_beach.txt": "sunny\n"}.items():
            p = os.path.join(self.lists, f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf8") as t:
                t.write(text)
        self.old = self.draw("beach/Anna_O_Berg/sfw/Anna_O_Berg_sfw_beach_lifeguard_00001_.png")
        self.other = self.draw("beach/Anna_O_Bergman/sfw/Anna_O_Bergman_sfw_beach_00001_.png")
        self.extra = self.draw("beach/Nobody_Known/sfw/Nobody_Known_sfw_beach_00001_.png")
        self.before = {f: store.read_json(store.own(f), None) for f in ("faces.json", "favourites.json", "clothes.json", "characters.json", "upgrade.json")}
        store.save_settings(library=self.lib, prompts=self.lists, wallpapers=os.path.join(self.dir, "walls"), libraries=[{"id": "", "name": "Mine", "path": self.lib}])
        mix._looked = -9.0

    def tearDown(self):
        store.save_settings(**{k: self.was[k] for k in ("library", "prompts", "wallpapers")}, libraries=self.was.get("libraries") or [])
        for f, x in self.before.items():
            p = store.own(f)
            if x is not None:
                store.write_json(p, x)
            elif os.path.exists(p):
                os.remove(p)
        p = os.path.join(store.DATA, "upgrade_lists.json")
        if os.path.exists(p):
            os.remove(p)
        mix._looked = -9.0

    def draw(self, rel):
        p = os.path.join(self.lib, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.effect_noise((40, 60), 50).convert("RGBA").save(p, dpi=(300, 300))
        os.utime(p, (1.6e9, 1.6e9))
        return rel

    def test_an_older_library_is_upgraded_once(self):
        p = store.sticker_path(self.old)
        pixels = Image.open(p).tobytes()
        self.assertGreater(upgrade.lists(), 0)
        self.assertEqual(upgrade.lists(), 0)
        mix._looked = -9.0
        self.assertIn("(freckles:1.1)", mix.data().people["Anna O'Berg"]["look"])
        self.assertTrue(os.path.isfile(os.path.join(store.DATA, "before_upgrade", "characters", "01_beach.txt")))
        got = upgrade.library(store.libraries()[0])
        self.assertEqual((got["written"], got["unknown"], got["failed"]), (2, 1, 0))
        self.assertIsNone(upgrade.library(store.libraries()[0]))
        x = store.prompt_of(self.old)
        self.assertEqual(x["source"], "picture")
        self.assertIn("(smile:1.1)", x["prompt"])
        self.assertNotIn("beach", x["prompt"].split(", "))
        with Image.open(p) as im:
            self.assertEqual(im.tobytes(), pixels)
            self.assertAlmostEqual(im.info["dpi"][0], 300, 0)
        self.assertEqual(int(os.path.getmtime(p)), 1600000000)
        self.assertEqual(store.prompt_of(self.extra)["source"], "none")

    def test_the_example_library_has_its_prompts(self):
        root = os.path.join(HOME, "libraries", "Example")
        for d, _, fs in os.walk(root):
            for f in fs:
                with Image.open(os.path.join(d, f)) as im:
                    words = json.loads(im.info["spacelemon"])["prompt"]
                got = pick.cut(words)
                self.assertTrue(got["look"] and got["clothes"] and got["pose"], f)
                self.assertEqual(words, upgrade.clean(words))

    def test_a_character_gets_another_name(self):
        store.write_json(store.own("faces.json"), {"anna o berg": self.old, "anna o bergman": self.other})
        store.write_json(store.own("favourites.json"), {"pictures": [self.old], "people": ["anna o berg"]})
        store.write_json(store.own("clothes.json"), {"anna o berg|beach": self.old})
        store.write_json(store.own("characters.json"), {"names": ["Anna O'Berg"], "born": ["Anna O'Berg"]})
        name, places, made = rename.rename("Anna O Berg", " Bea  Lund ")
        new = "beach/Bea_Lund/sfw/Bea_Lund_sfw_beach_lifeguard_00001_.png"
        self.assertEqual((name, places[""]), ("Bea Lund", {self.old: new}))
        self.assertTrue(os.path.isfile(store.sticker_path(new)))
        self.assertTrue(os.path.isfile(store.sticker_path(self.other)))
        self.assertEqual(store.read_json(store.own("faces.json"), {}), {"bea lund": new, "anna o bergman": self.other})
        self.assertEqual(store.read_json(store.own("favourites.json"), {}), {"pictures": [new], "people": ["bea lund"]})
        self.assertEqual(store.read_json(store.own("clothes.json"), {}), {"bea lund|beach": new})
        self.assertEqual(store.read_json(store.own("characters.json"), {}), {"names": ["Bea Lund"], "born": ["Bea Lund"]})
        mix._looked = -9.0
        self.assertEqual(set(mix.data().people), {"Bea Lund", "Anna O'Bergman"})
        self.assertEqual(mix.data().people["Bea Lund"]["job"], "lifeguard")
        self.assertIn("Bea Lund", mix.data().scenes[("beach", "sfw")])
        self.assertEqual(store.prompt_of(new)["source"], "list")
        j = {"library": "", "title": "Anna O Berg", "stem": "Anna_O_Berg_sfw_beach", "old": self.old, "face_of": "made:anna_o_berg.png", "prompt": "red hair"}
        self.assertTrue(rename.draft(j, "Anna O Berg", name, places, made))
        self.assertEqual(j, {"library": "", "title": "Bea Lund", "stem": "Bea_Lund_sfw_beach", "old": new, "face_of": "made:bea_lund.png", "prompt": "red hair"})
        rename.rename("Bea Lund", "BEA Lund")  # only other capitals
        self.assertIn("BEA_Lund", os.listdir(os.path.join(self.lib, "beach")))

    def test_names_that_are_refused(self):
        for new in ("", "  ", "123", "Anna O'Bergman", "Nobody Known", "A/B", "Bea, nurse", "Schoolgirl Bea", "Anna O Berg"):
            with self.assertRaises(store.Problem, msg=new):
                rename.rename("Anna O Berg", new)
        with self.assertRaises(store.Problem):
            rename.rename("Somebody Else", "Bea Lund")

    def test_a_picture_in_use_keeps_everything_as_it_was(self):
        real = os.rename

        def busy(a, b):
            if a.endswith("_lifeguard_00001_.png"):
                raise PermissionError(a)
            real(a, b)
        with mock.patch.object(rename.os, "rename", busy), mock.patch.object(rename.time, "sleep"):
            with self.assertRaises(store.Problem):
                rename.rename("Anna O Berg", "Bea Lund")
        self.assertTrue(os.path.isfile(store.sticker_path(self.old)))
        self.assertIn("Anna O'Berg", mix.data().people)


class Models(unittest.TestCase):
    def test_list_of_files(self):
        ids = [p["id"] for p in parts.LIST]
        self.assertEqual(len(ids), len(set(ids)))
        for p in parts.LIST:
            self.assertIn(p["need"], ("needed", "recommended", "optional"))
            for f in p["files"]:
                self.assertTrue(parts._allowed(f["url"]), f["url"])
                self.assertEqual(urlsplit(f["page"]).scheme, "https")
                self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(f["size"], 0)
                self.assertTrue(f["licence"])
                parts.path(f)
        self.assertEqual({p["id"] for p in parts.LIST if p["need"] == "needed"}, {"model", "basics", "detailers"})
        self.assertEqual(next(p for p in parts.LIST if p["id"] == "video")["need"], "optional")

    def test_default_detailers_are_on_and_their_files_are_in_the_first_setup(self):
        graph = store.read_json(os.path.join(HOME, "app", "graph.json"), {})
        rows = detail.load(graph)
        self.assertEqual([x["name"] for x in rows], ["Face", "Eyes", "Hands"])
        needed = {f["to"] for p in parts.LIST if p["need"] == "needed" for f in p["files"]}
        for x in rows:
            self.assertTrue(x["on"], x["name"])
            self.assertIn("ultralytics/" + x["model"], needed)

    def test_other_sites_are_refused(self):
        for u in ("http://huggingface.co/x", "https://example.com/x", "https://huggingface.co.example.com/x", "file:///c:/x"):
            self.assertFalse(parts._allowed(u), u)

    def test_files_stay_in_the_models_folder(self):
        with self.assertRaises(store.Problem):
            parts.path({"to": "../../../outside.txt"})

    def test_nothing_without_a_yes(self):
        for agreed in (None, False, "yes", 1):
            with self.assertRaises(store.Problem):
                parts.download(["model"], agreed)

    def test_another_illustrious_model_works(self):
        d = os.path.join(TMP.name, "models")
        os.makedirs(d, exist_ok=True)
        head = json.dumps({"conditioner.embedders.1.model.x": {"dtype": "F16", "shape": [1], "data_offsets": [0, 2]}}).encode()
        with open(os.path.join(d, "someIllustrious_v1.safetensors"), "wb") as f:
            f.write(len(head).to_bytes(8, "little") + head + b"\0\0")
        with open(os.path.join(d, "broken.safetensors"), "wb") as f:
            f.write(b"nothing")
        store.save_settings(model_folders=[d])
        try:
            self.assertEqual(store.model(), "someIllustrious_v1.safetensors")
            self.assertTrue(face.fits(os.path.join(d, "someIllustrious_v1.safetensors")))
            with open(os.path.join(d, store.DEFAULT_MODEL), "wb") as f:  # the WAI model goes first when it is there
                f.write(b"x")
            self.assertEqual(store.model(), store.DEFAULT_MODEL)
            os.remove(os.path.join(d, store.DEFAULT_MODEL))
        finally:
            store.save_settings(model_folders=[])
        self.assertEqual(store.usable(), "")


class Downloads(unittest.TestCase):
    """The transfer itself, with a site on this computer."""

    @classmethod
    def setUpClass(cls):
        cls.body, cls.asked, cls.cut = os.urandom(3_000_000), [], True

        class Site(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/signin":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"<html>")
                    return
                at = int((re.match(r"bytes=(\d+)-", self.headers.get("Range") or "") or [0, 0])[1])
                cls.asked.append(at)
                self.send_response(206 if at else 200)
                self.send_header("Content-Length", str(len(cls.body) - at))
                self.end_headers()
                if cls.cut:  # the line breaks once, in the middle
                    cls.cut = False
                    self.wfile.write(cls.body[:1_500_000])
                    return
                self.wfile.write(cls.body[at:])
        cls.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.was = parts.LIST, parts.ROOT, parts.TRY
        parts.ROOT, parts.TRY = os.path.join(TMP.name, "got"), "test"
        os.makedirs(parts.ROOT, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        parts.LIST, parts.ROOT, parts.TRY = cls.was
        cls.site.shutdown()

    def get(self, path, right=True):
        f = {"to": "x" + path + ".bin", "url": f"http://127.0.0.1:{self.site.server_port}{path}", "page": "https://huggingface.co/x", "licence": "x", "size": len(self.body),
             "sha256": hashlib.sha256(self.body).hexdigest() if right else "0" * 64}
        parts.LIST = [{"id": "t", "name": "t", "need": "optional", "about": "", "files": [f]}]
        parts.download(["t"], True)
        end = time.time() + 40
        while parts.NOW["busy"] and time.time() < end:
            time.sleep(.05)
        return f

    def test_continues_after_a_break(self):
        f = self.get("/ok")
        self.assertEqual(parts.NOW["error"], "")
        self.assertTrue(parts.here(f))
        self.assertEqual(len(self.asked), 2)
        self.assertGreater(self.asked[1], 0)

    def test_wrong_checksum_is_not_used(self):
        type(self).cut = False
        f = self.get("/wrong", right=False)
        self.assertIn("not the file it should be", parts.NOW["error"])
        self.assertFalse(os.path.exists(parts.path(f)) or os.path.exists(parts.path(f) + ".part"))

    def test_sign_in_page_is_not_a_file(self):
        f = self.get("/signin")
        self.assertIn("sign in", parts.NOW["error"])
        self.assertFalse(parts.here(f))


class Wallpapers(unittest.TestCase):
    def test_sizes(self):
        for _, rows in wall.SIZES:
            for w, h, _ in rows:
                wall.check(w, h)
                bw, bh = wall.base(w, h)
                self.assertEqual((bw % 64, bh % 64), (0, 0))
                self.assertLess(abs(bw / bh / (w / h) - 1), .06, (w, h))
        for w, h in ((100, 100), (6000, 1000), (5120, 700), (640, 2000)):
            with self.assertRaises(store.Problem):
                wall.check(w, h)


class Server(unittest.TestCase):
    """The app's own server, without the engine."""

    def test_only_its_own_window_may_use_it(self):
        from aiohttp.test_utils import TestClient, TestServer

        async def go():
            main.HOSTS.clear()
            async with TestClient(TestServer(main.app)) as c:
                main.HOSTS.add(f"127.0.0.1:{c.port}")
                for path in ("/api/state", "/api/parts", "/api/advanced", "/api/libraries", "/api/library", "/api/themes", "/api/wallpapers", "/api/setup"):
                    r = await c.get(path)
                    self.assertEqual(r.status, 200, path)
                self.assertFalse((await (await c.get("/api/parts")).json())["ready"])
                self.assertEqual((await c.get("/api/state", headers={"Origin": "https://example.com"})).status, 403)
                self.assertEqual((await c.post("/api/parts/download", json={"ids": ["model"], "agreed": True})).status, 403)
                r = await c.post("/api/parts/download", json={"ids": ["model"]}, headers={"X-Studio": "1"})
                self.assertEqual(r.status, 400)
                main.THERE = lambda: False  # its window was closed: the next window must start its own server
                try:
                    self.assertEqual((await c.get("/api/state")).status, 503)
                finally:
                    main.THERE = lambda: True
        asyncio.run(go())


class Packs(unittest.TestCase):
    """Importing prompt files for ratings."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.prompts = os.path.join(self.dir, "prompts")
        for p, t in {"sfw/rating.txt": "--- COMMON PROMPT ---\n1girl, adult woman, {prompt}\n--- NEGATIVE ---\nchild, lowres\n", "sfw/01_beach.txt": "Ann Lee | sun hat, smile\n"}.items():
            self.put(os.path.join(self.prompts, p), t)
        self.was = store.settings
        now = {**store.settings(), "prompts": self.prompts}
        store.settings = lambda: now

    def tearDown(self):
        store.settings = self.was
        shutil.rmtree(self.dir, ignore_errors=True)

    def put(self, p, text):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf8") as f:
            f.write(text)
        return p

    def zip(self, files):
        p = os.path.join(self.dir, "pack.zip")
        with zipfile.ZipFile(p, "w") as z:
            for k, v in files.items():
                z.writestr(k, v)
        return p

    def read(self, rel):
        with open(os.path.join(self.prompts, rel), encoding="utf8") as f:
            return f.read()

    def test_a_zip_adds_a_new_rating(self):
        z = self.zip({"My pack/nsfw+/rating.txt": "--- COMMON PROMPT ---\n1girl, adult woman, {prompt}\n--- NEGATIVE ---\nchild, teen\n", "My pack/nsfw+/01_beach.txt": "Ann Lee | red coat\nEve Orr | blue coat\n", "My pack/read me.txt": "hello"})
        seen = packs.look([z])
        self.assertEqual([(r["name"], r["files"], r["prompts"], r["new"]) for r in seen["ratings"]], [("nsfw+", 2, 2, True)])
        self.assertEqual(store.ratings(), ["sfw"])  # looking changes nothing
        self.assertEqual(packs.take([z])["prompts"], 2)
        self.assertEqual(store.ratings(), ["sfw", "nsfw+"])
        self.assertIn("child, teen", self.read("nsfw+/rating.txt"))  # the negative prompt stays whole

    def test_own_lines_stay_unless_replaced(self):
        z = self.zip({"sfw/beach.txt": "ann lee |  Sun hat, smile\nEve Orr | blue coat\n", "sfw/rating.txt": "--- COMMON PROMPT ---\nother\n"})
        self.assertEqual(packs.look([z])["ratings"][0]["there"], 2)
        self.assertEqual(packs.take([z])["prompts"], 1)
        self.assertEqual(self.read("sfw/01_beach.txt").splitlines(), ["Ann Lee | sun hat, smile", "Eve Orr | blue coat"])
        self.assertIn("{prompt}", self.read("sfw/rating.txt"))
        self.assertEqual(packs.take([z])["files"], 0)
        packs.take([z], replace=True)
        self.assertIn("other", self.read("sfw/rating.txt"))
        kept = [f for d, _, fs in os.walk(os.path.join(store.DATA, "removed")) for f in fs if "prompts_" in d]
        self.assertIn("01_beach.txt", kept)

    def test_loose_files_need_a_rating(self):
        p = self.put(os.path.join(self.dir, "Downloads", "04_western.txt"), "Ann Lee | brown hat\n")
        self.assertEqual(packs.look([p])["ratings"][0]["name"], "")
        self.assertEqual(packs.look([os.path.dirname(p)])["ratings"][0]["name"], "")  # a folder is not a rating just because it has text in it
        for r in ("", "../x", "Downloads"):
            with self.assertRaises(store.Problem):
                packs.take([p], r)
        packs.take([p], "nsfw")
        self.assertIn("brown hat", self.read("nsfw/04_western.txt"))

    def test_adults_only(self):
        z = self.zip({"nsfw/01_beach.txt": "Ann Lee | red coat\nEve Orr | teenager, blue coat\n", "nsfw/02_school_kids.txt": "Ann Lee | coat\n", "teen/rating.txt": "--- COMMON PROMPT ---\nx\n", "teen/a.txt": "Ann Lee | coat\n"})
        self.assertEqual(packs.look([z])["left"], 1)
        packs.take([z], "nsfw")
        self.assertNotIn("teenager", self.read("nsfw/01_beach.txt"))
        self.assertNotIn("teen", os.listdir(self.prompts))

    def test_nothing_lands_outside_the_prompts_folder(self):
        packs.take([self.zip({"../../nsfw/..\\..\\evil.txt": "Ann Lee | coat\n", "nsfw/a.exe": "x", "C:/nsfw/b.txt": "Ann Lee | hat\n"})], "nsfw")
        every = [os.path.relpath(os.path.join(d, f), self.dir) for d, _, fs in os.walk(self.dir) for f in fs]
        self.assertTrue(all(x.startswith("prompts") or x == "pack.zip" for x in every), every)
        self.assertFalse([x for x in every if x.endswith(".exe")])

    def test_other_files_are_refused(self):
        bad = self.put(os.path.join(self.dir, "bad.zip"), "not a zip")
        for p in (bad, self.put(os.path.join(self.dir, "x.txt"), "just a letter"), os.path.join(self.dir, "none.zip")):
            with self.assertRaises(store.Problem):
                packs.look([p])

    def test_the_app_comes_with_two_ratings(self):
        have = {x for x in os.listdir(os.path.join(HOME, "prompts")) if os.path.isdir(os.path.join(HOME, "prompts", x))}
        self.assertEqual(have - {"characters", "themes"}, {"sfw", "nsfw"})

    def test_the_optional_pack_can_be_imported(self):
        sys.path.insert(0, os.path.join(HOME, "tools"))
        import pack_prompts
        with zipfile.ZipFile(pack_prompts.ZIP) as z:
            self.assertEqual({n: z.read(n) for n in z.namelist()}, pack_prompts.files(), "run tools/pack_prompts.py")
        seen = packs.look([pack_prompts.ZIP])
        self.assertEqual([r["name"] for r in seen["ratings"]], ["nsfw+", "nsfw++"])
        self.assertEqual(seen["left"], 0)
        packs.take([pack_prompts.ZIP])
        self.assertEqual(store.ratings(), ["sfw", "nsfw+", "nsfw++"])


class RandomLook(unittest.TestCase):
    def test_new_characters_without_a_prompt(self):
        """Everybody gets a look of their own, without clothes in it, and always an adult."""
        looks = {store.choose(store.LOOK) for _ in range(40)}
        self.assertGreater(len(looks), 30)
        for x in looks:
            self.assertNotIn("{", x)
            self.assertIn("mature female", mix.split(x, "Ann Lee")[0])
            store.final_prompt(x, "", "")


class Background(unittest.TestCase):
    def test_marked_part(self):
        """The flat background goes, shaded white clothes and everything outside the mark stay."""
        import numpy as np
        from PIL import Image
        import edit
        px = np.full((300, 300, 4), 255, np.uint8)
        px[60:240, 60:240, :3] = 20  # a figure with a dark line around it
        px[70:230, 70:150, :3] = np.linspace(215, 255, 160)[:, None, None]  # white clothes, with a shadow
        px[100:130, 180:210, :3] = 255  # a gap
        mark = np.zeros((300, 300, 4), np.uint8)
        mark[80:290, 40:260] = 255
        new = np.asarray(edit.unback(Image.fromarray(px, "RGBA"), Image.fromarray(mark, "RGBA")))
        self.assertEqual(new[115, 195, 3], 0)
        self.assertEqual(new[280, 150, 3], 0)
        self.assertTrue((new[80:220, 75:145, 3] == 255).all())
        self.assertTrue((new[:80] == px[:80]).all())
        page = np.asarray(edit.unback(Image.fromarray(px, "RGBA"), Image.fromarray(mark, "RGBA"), solid=True))
        self.assertTrue((page[..., 3] == 255).all())
        with self.assertRaises(store.Problem):
            edit.unback(Image.fromarray(px, "RGBA"), Image.fromarray(mark * 0, "RGBA"))


class Shapes(unittest.TestCase):
    def test_level_poses_are_wide(self):
        for x in ("lying", "red hair, on back, smile", "lying on stomach", "lying down", "on her side", "(lying on back, coat:1.2)", "sleeping", "reclining on a couch", "face down", "sunbathing", "doing push-ups"):
            self.assertTrue(store.level(x), x)
        for x in ("standing", "weapon on back", "sleeping, sitting", "sitting on stool", "hand on side", "backpack on back", "leaning back", "underlying glow", ""):
            self.assertFalse(store.level(x), x)

    def test_larger_page(self):
        """Another try gets more room in the same shape, and never too much."""
        import engine
        for w, h in [*engine.PAGE.values(), *engine.SIZES.values()]:
            last = w * h
            for n in range(1, engine.TRIES + 1):
                W, H = engine.larger(w, h, n)
                self.assertTrue(last <= W * H <= engine.MOST * 1.01, (w, h, n, W, H))
                self.assertLess(abs(W / H / (w / h) - 1), .01)
                self.assertEqual((W % 8, H % 8), (0, 0))
                last = W * H

    def test_best_try_in_the_right_size(self):
        import engine
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as d:
            old, engine.DRAFTS = engine.DRAFTS, d
            try:
                os.makedirs(os.path.join(d, "a"))
                j = {"id": "a", "shape": "landscape"}
                for n, foot in enumerate((600, 300, 700, 400)):  # how wide the figure is where it leaves the page
                    w, h = engine.larger(1344, 896, n)
                    im = Image.new("RGB", (w, h), "white")
                    ImageDraw.Draw(im).rectangle((500, 200, 500 + foot, h), fill="navy")
                    im.save(os.path.join(d, "a", f"{n}.png"))
                    more, name = engine.Engine.settle(j, f"{n}.png")
                    self.assertEqual(more, n < 3)
                self.assertEqual(name, "1.png")
                with Image.open(os.path.join(d, "a", name)) as im:
                    self.assertEqual(im.size, (1344, 896))
            finally:
                engine.DRAFTS = old

    def test_one_person_only(self):
        """Two people: drawn again up to three times, with another seed. One person who is cut off is still better than two."""
        import engine
        import people
        from PIL import Image, ImageDraw

        def drawn(d, n, foot=0):
            im = Image.new("RGB", (1344, 896), "white")
            ImageDraw.Draw(im).rectangle((500, 200, 700 + foot, 896 if foot else 700), fill="navy")
            im.save(os.path.join(d, "a", f"{n}.png"))
            return f"{n}.png"
        for fits, seen, feet, steps, best, pair in ((True, [1, 1, 0], [0, 0, 0], [1, 1, 0], "2.png", False), (True, [1, 1, 1, 1], [0] * 4, [1, 1, 1, 0], "0.png", True),
                                                    (False, [1, 0], [0, 400], [1, 0], "1.png", False), (True, [0], [0], [0], "0.png", False)):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(engine, "DRAFTS", d), mock.patch.object(people, "several", mock.Mock(side_effect=[bool(x) for x in seen])):
                os.makedirs(os.path.join(d, "a"))
                j = {"id": "a", "shape": "landscape"}
                for n, foot in enumerate(feet):
                    more, name = engine.Engine.settle(j, drawn(d, n, foot), fits)
                    self.assertEqual(more, bool(steps[n]), (seen, n))
                    self.assertEqual(j["page"], [1344, 896])
                self.assertEqual((name, j["pair"], j.get("pairs", 0), j.get("try", 0)), (best, pair, sum(steps), 0))
        new = {"mode": "new", "scene": ""}
        self.assertTrue(engine.Engine.may_check({**new, "crop": True}))
        for x in ({"mode": "redraw"}, {"scene": "beach"}, {"kind": "wear"}):
            self.assertFalse(engine.Engine.may_check({**new, **x}))

    def test_people_are_counted(self):
        import numpy
        import people
        import pose
        import read
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1344, 896), "white")
        ImageDraw.Draw(im).rectangle((200, 200, 400, 800), fill="navy")
        ImageDraw.Draw(im).rectangle((800, 200, 1000, 800), fill="navy")
        with mock.patch.object(read, "here", lambda: True):
            for got, two in (({"solo": .95}, False), ({"2girls": .7, "multiple girls": .6}, True), ({"solo": .8, "multiple views": .5}, False), ({}, False)):
                with mock.patch.object(read, "scores", lambda im: got):
                    self.assertEqual(people.several(im), two, got)
            with mock.patch.object(read, "scores", mock.Mock(side_effect=OSError("x"))):
                self.assertFalse(people.several(im))
        for sure, two in ((.8, True), (.1, False)):
            with mock.patch.object(read, "here", lambda: False), mock.patch.object(pose, "READER", __file__), mock.patch.object(pose, "_find", lambda rgb: (numpy.zeros((133, 2)), numpy.full(133, sure))):
                self.assertEqual(people.several(im), two)
        self.assertEqual(people._apart(Image.new("RGB", (300, 300), "white")), 0)

    def test_a_little_cut_off(self):
        """Only the missing strip is drawn, once; the rest of the picture is not touched."""
        import edit
        import engine
        import numpy as np
        from PIL import Image, ImageDraw
        for side, box in {"bottom": (300, 400, 380, 1344), "top": (300, 0, 380, 900), "left": (0, 600, 500, 660), "right": (400, 600, 896, 660)}.items():
            with tempfile.TemporaryDirectory() as d, mock.patch.object(engine, "DRAFTS", d), mock.patch.object(engine, "INPUT", d):
                os.makedirs(os.path.join(d, "a"))
                im = Image.new("RGB", (896, 1344), "white")
                ImageDraw.Draw(im).rectangle(box, fill="navy")
                im.save(os.path.join(d, "a", "0.png"))
                j = {"id": "a"}
                more, _ = engine.Engine.settle(j, "0.png")
                self.assertTrue(more and j["grow"] and not j.get("try"), side)
                with Image.open(os.path.join(d, "a_wide.png")) as wide, Image.open(os.path.join(d, "a_strip.png")) as strip:
                    page, mark = np.asarray(wide).astype(int), np.asarray(strip)
                self.assertLess(abs(page.shape[1] / page.shape[0] - 896 / 1344), .01)
                self.assertLess((mark > 0).mean(), .15)
                done = page.copy()
                done[mark > 0] = 250  # drawn: background that is not quite white
                Image.fromarray(done.astype(np.uint8)).save(os.path.join(d, "a", "1.png"))
                more, name = engine.Engine.settle(j, "1.png")
                self.assertEqual((more, name), (False, "1.png"), side)
                self.assertFalse(os.path.isfile(os.path.join(d, "a_wide.png")))
                with Image.open(os.path.join(d, "a", name)) as out:
                    self.assertEqual(out.size, (896, 1344))
                    self.assertFalse(engine.cut_sides(out))

    def test_another_shape_gives_room(self):
        import engine
        self.assertGreater(1 / 1.4, engine.other_shape(960, 1280, {"bottom": .5})[0] / engine.other_shape(960, 1280, {"bottom": .5})[1])
        W, H = engine.other_shape(896, 1344, {"left": .5})
        self.assertGreater(W / H, 896 / 1344)
        self.assertEqual(engine.other_shape(960, 1280, {"left": .5, "top": .5}), (960, 1280))

    def test_pose_on_another_shape(self):
        import pose
        p = {"w": 896, "h": 1344, "strength": .8, "points": [[.5, .1], [.5, .9]] + [None] * 16}
        q = pose.onto(p, 1344, 896)
        self.assertAlmostEqual(q["points"][0][0], .5)
        self.assertAlmostEqual(q["points"][1][1], .9)


class Men(unittest.TestCase):
    def test_who_is_a_man(self):
        for text, want in {"adult man, red hair": True, "Male_Focus, beard": True, "1boy, solo, hat": True, "1boy, red hair": False, "red hair, smile": False, "": False}.items():
            self.assertEqual(store.man(text), want, text)

    def test_shared_prompt_of_a_man(self):
        c, n = mix.shared("noir", "sfw")
        full, neg = store.final_prompt("adult man, beard, black suit", c, n)
        for x in ("1boy", "solo", "adult man", "(mature male:1.2)", "beard"):
            self.assertIn(x, full.split(", "))
        self.assertNotRegex(full, r"1girl|woman|female|long gloves|victory rolls|revealing")
        self.assertNotIn("1boy", neg.split(", "))
        self.assertIn("childlike", neg)
        woman = store.final_prompt("red hair", c, n)
        self.assertIn("1girl, solo, adult female, adult woman", woman[0])
        with self.assertRaises(store.Problem):
            store.final_prompt("adult man, young boy", c, n)

    def test_men_and_women_keep_their_own_outfits(self):
        d = mix.data()
        men = {n for n, p in d.people.items() if p["man"]}
        self.assertGreater(len(men), 100)
        for t in store.themes():
            for man in (True, False):
                self.assertTrue(all((mix.base(n) in men) == man for n in mix.outfits(t, "sfw", man)), t)
        m = mix.mix("", "pirate", "nsfw", text="adult man, red hair")
        self.assertTrue(m["man"] and m["lent"] and m["scene"])

    def test_no_shirt_stays_with_the_outfit(self):
        import animate
        import wear
        text = "adult man, smile, topless male, red shorts"
        self.assertEqual(wear.parts(text)[0], ["topless male", "red shorts"])
        self.assertEqual(animate._worn({"prompt": text}), ["red shorts"])
        self.assertNotIn("topless male", wear.dress(text, ["white shirt", "blue jeans"]))
        for (t, r), rows in mix.data().scenes.items():
            for n, x in rows.items():
                if "topless male" in mix.tags(x):
                    self.assertTrue(mix.data().people[mix.base(n)]["man"], n)

    def test_names_and_movements(self):
        import animate
        self.assertIn(store.random_name(man=True).split()[0].lower(), store.MEN)
        self.assertEqual(animate._his("An adult woman. She turns her head and winks with her eyes; it suits her."), "An adult man. He turns his head and winks with his eyes; it suits him.")


class BackgroundList(unittest.TestCase):
    def test_every_theme_has_its_own(self):
        rows = wall.scenes()
        for t in store.themes():
            self.assertGreaterEqual(sum(t in x["themes"] for x in rows), 3, t)
        self.assertTrue(all("pirate" in x["themes"] for x in wall.fitting("pirate_queens", rows)))
        self.assertTrue(all(not x["themes"] for x in wall.fitting("zebra", rows)))
        self.assertTrue(all(x["themes"] for x in wall.offered() if x["name"] in ("Saloon", "Oasis", "Bakery kitchen")))

    def test_the_list_that_comes_back_is_the_same(self):
        with open(os.path.join(HOME, "prompts", "backgrounds.txt"), encoding="utf8") as f:
            self.assertEqual(f.read(), wall.READY)


class FindByTags(unittest.TestCase):
    HAVE = {"a": {"long red hair", "glasses", "witch hat"}, "b": {"red hair", "holding bow (weapon)"}, "c": {"blue hair", "glasses", "chat"}}

    def test_find(self):
        import find
        with mock.patch.object(find, "index", lambda: self.HAVE):
            for text, want in {"red hair": "ab", "red_hair, glasses": "a", "red hair, -glasses": "b", "(glasses:1.2)": "ac", "hat": "a", "-hat": "bc", "blu": "c", "blu, glasses": "",
                               "bow (weapon)": "b", "-gla": "abc", "": "abc", ",": "abc", "nothing": ""}.items():
                self.assertEqual("".join(find.pictures(text)), want, text)
            self.assertEqual(find.tags("-gla"), [{"tag": "glasses", "n": 2}])
            self.assertEqual(find.tags("r"), [])

    def test_plain(self):
        import find
        self.assertEqual([find.plain(x) for x in ("(Long_Hair:1.2)", "bow \\(weapon\\)", "((smile))", "1girl")], ["long hair", "bow (weapon)", "smile", "1girl"])


class Retry(unittest.TestCase):
    def test_restart(self):
        """The same picture starts again at the front of the queue, and nobody sees it as stopped meanwhile."""
        import asyncio
        import engine
        E, calls = engine.Engine(), []
        E.ready = True
        j = {"id": "a", "status": "working", "phase": "draft", "onward": True, "try": 2, "prompt_id": "p1", "seed": 5, "kind": None}
        E.jobs, E.frames = {"a": j}, {"a": (7, "", b"")}

        async def get(path):
            return {"queue_running": [[0, "p1"]], "queue_pending": []}

        async def post(path, data):
            calls.append((path, data))
            self.assertIn(j["status"], engine.LIVE)
            return 200, {"prompt_id": "p2"}
        E.get, E.post = get, post
        E.client = "c"
        with mock.patch.object(E, "build", lambda j: {}), mock.patch.object(E, "may_check", lambda j: False), mock.patch.object(engine.parts, "need", lambda: None):
            asyncio.run(E.restart(j))
        self.assertEqual([c[0] for c in calls], ["/interrupt", "/prompt"])
        self.assertTrue(calls[1][1]["front"])
        self.assertEqual((j["prompt_id"], j["status"], j["phase"]), ("p2", "waiting", "full"))
        self.assertNotEqual(j["seed"], 5)
        self.assertNotIn("try", j)
        self.assertNotIn("sending", j)
        self.assertFalse(E.frames)

    def test_only_what_is_being_drawn(self):
        import engine
        may = engine.Engine.may_restart
        self.assertTrue(may({"status": "working", "phase": "draft"}))
        self.assertTrue(may({"status": "working", "phase": "finish", "onward": True}))
        self.assertFalse(may({"status": "working", "phase": "finish"}))
        self.assertFalse(may({"status": "waiting", "phase": "draft"}))
        self.assertFalse(may({"status": "working", "phase": "edit", "kind": "edit"}))


class ReadingTags(unittest.TestCase):
    GOT = {"1girl": .99, "solo": .98, "red hair": .9, "brown hair": .4, "long hair": .9, "green eyes": .8, "dress": .9, "blue dress": .8, "boots": .7, "sitting": .8, "smile": .9, "holding book": .7,
           "simple background": .9, "outdoors": .5, "english text": .8, "medium breasts": .5, "large breasts": .6, "owl": .7, "leaf": .4, "bow (weapon)": .9, "holding": .9, "brown footwear": .8}

    def test_pieces(self):
        """Each tag goes to its own piece, with one hair colour, and nothing about the page or the file."""
        import read
        got = read.sorted_out(self.GOT, "sfw")
        self.assertEqual(got["look"], ["red hair", "long hair", "green eyes", "large breasts"])
        self.assertEqual(got["clothes"], ["blue dress", "boots"])
        self.assertEqual(set(got["pose"]), {"sitting", "smile"})
        self.assertEqual(got["actions"], ["holding book"])
        self.assertIn("owl", got["special"])
        self.assertIn(r"bow \(weapon\)", sum(got.values(), []))
        for x in ("solo", "outdoors", "english text", "leaf", "simple background"):
            self.assertNotIn(x, sum(got.values(), []))

    def test_adults_only(self):
        import read
        import store
        with self.assertRaises(store.Problem):
            read.sorted_out({**self.GOT, "child": .5})

    def test_rating(self):
        """A picture that shows more than the chosen rating only gives the words that fit it."""
        import read
        self.assertNotIn("nude", sum(read.sorted_out({"nude": .9, "red hair": .9}, "sfw").values(), []))

    def test_without_the_model(self):
        import read
        old, read.FILES = read.FILES, ["nowhere.onnx"]
        try:
            self.assertIsNone(read.tags("x.png"))
        finally:
            read.FILES = old


class Backgrounds(unittest.TestCase):
    P, C, N = "red hair, coat, boots", "1girl, solo, adult woman, (white background, simple background:1.2), {prompt}, masterpiece", "scenery, blurry"

    def test_prompt(self):
        """The background takes the place of the white page; without one only the words for one character get stronger."""
        import store
        import wall
        full, neg = wall.behind(self.P, self.C, self.N, "beach, palm tree")
        self.assertIn("beach, palm tree", full)
        self.assertIn("red hair", full)
        self.assertNotIn("white background", full)
        self.assertNotIn("scenery,", neg)
        plain, no = store.final_prompt(self.P, self.C, self.N)
        alone, never = wall.behind(self.P, self.C, self.N, "")
        self.assertEqual(alone, "(white background, simple background:1.2), (1girl, solo:1.2), " + plain.replace("1girl, solo, ", "", 1).replace("(white background, simple background:1.2), ", ""))
        self.assertTrue(never.endswith(no))
        near, _ = wall.behind(self.P, self.C, self.N, "beach", "night", "upper")
        self.assertIn("upper body", near)
        self.assertIn("moonlight", near)
        self.assertNotIn("full body", near)
        with self.assertRaises(store.Problem):
            wall.behind(self.P, self.C, self.N, "teenager in a park")

    def test_create_is_one_character_on_white(self):
        """Whatever the words say: no other people, no place, always solo on a white page."""
        import wall
        full, _ = wall.behind("red hair, 1boy, (2girls, coat:1.2), outdoors, city background, (blue sky:1.1), boots", "1girl, adult woman, {prompt}, masterpiece, detailed background", self.N, "")
        self.assertTrue(full.startswith("(white background, simple background:1.2), (1girl, solo:1."), full)
        self.assertEqual(full.count("white background"), 1)
        self.assertIn("(coat:1.2)", full)
        for x in ("1boy", "2girls", "outdoors", "city background", "blue sky", "detailed background"):
            self.assertNotIn(x, full)
        his, neg = wall.behind("adult man, male focus, black hair, coat, multiple boys", self.C, self.N, "")
        self.assertTrue("1boy" in his and "solo" in his and "white background" in his and "multiple boys" in neg)
        self.assertNotIn("multiple boys", his)
        self.assertIn("white background", wall.behind("red hair, coat", "", "", "")[0])

    def test_washed_out_drafts_are_mended(self):
        import wall
        j = {"full": "(white background, plain background, simple background:1.5), (1girl, solo:1.5), red hair", "full_negative": "(scenery, detailed background, architecture, building, landscape, indoors, outdoors:1.2), blurry"}
        wall.mend(j)
        self.assertEqual(j, {"full": "(white background, simple background:1.2), (1girl, solo:1.2), red hair", "full_negative": "blurry"})
        wall.mend(k := {"full": "forest, red hair"})
        self.assertEqual(k, {"full": "forest, red hair"})

    def test_themes_are_simple(self):
        """A theme says what it is in a few words. A list of decorations in every picture fights with the outfit and makes it fussy."""
        for f in sorted(os.listdir(os.path.join(HOME, "prompts", "themes"))):
            with open(os.path.join(HOME, "prompts", "themes", f), encoding="utf8") as x:
                words = ", ".join(y.strip() for y in x if y.strip() and not y.startswith("#"))
            self.assertTrue(words, f)
            self.assertLessEqual(len(mix.tags(words)), 3, f)
            self.assertNotRegex(words, r":\d", f)

    def test_create_has_no_scenery(self):
        """What stands around somebody goes, wherever it is written. What they wear, hold or are stays."""
        import pick, rules, store, wall
        full, neg = wall.behind("red hair, castle, city walker, (palm tree, starry sky print:1.2), on bed, snow boots, beach ball, enchanted forest, holding sword", "1girl, adult woman, {prompt}, (medieval:1.3), throne room, masterpiece", "scenery, blurry", "")
        for x in ("castle", "palm tree", "on bed", "forest", "throne room"):
            self.assertNotIn(x, full)
        for x in ("city walker", "(starry sky print:1.2)", "snow boots", "beach ball", "holding sword", "(medieval:1.3)"):
            self.assertIn(x, full)
        self.assertTrue(store.whole(full, neg)[0].startswith("(white background, "))
        self.assertIn("castle", wall.behind("red hair, castle", self.C, self.N, "hills")[0])  # Scene keeps its places
        for t in store.themes():
            self.assertEqual([x for x in rules.theme_tags(t).get("props", []) if store.PLACE.match(x)], [])
        self.assertEqual([x for x in pick.KNOWN if store.PLACE.match(x)], [])

    def test_create_stresses_one_character(self):
        """1girl or 1boy and solo come first with weight, once, and other people weigh against it, once."""
        import wall
        for words, who in (("red hair, coat", "1girl"), ("adult man, male focus, red hair, coat", "1boy")):
            full, neg = wall.behind(words, self.C, "blurry, 2girls, (multiple girls, text:1.2), multiple views", "")
            self.assertTrue(full.startswith(f"{wall.WHITE}, ({who}, solo:1."), full)
            self.assertEqual((full.count(who), full.count("solo")), (1, 1))
            self.assertTrue(neg.startswith(f"(multiple girls, multiple boys"), neg)
            self.assertEqual((neg.count("2girls"), neg.count("multiple girls"), neg.count("multiple views")), (1, 1, 1))
            self.assertIn("(text:1.2)", neg)
            self.assertIn("childlike", neg)
            self.assertIn("adult man" if who == "1boy" else "adult woman", full)
            whole, never = store.whole(full, neg)  # and the words for the whole body leave it alone
            self.assertTrue(whole.startswith(f"{wall.WHITE}, ({who}, solo:1."), whole)
            self.assertIn("multiple girls", never)
        self.assertNotIn("solo:1.", wall.behind(self.P, self.C, self.N, "forest")[0])  # a scene stays as it was

    def test_saved_whole_and_never_cropped(self):
        import engine
        j = {"id": "a", "stem": "x", "mode": "new", "scene": "beach", "crop": True, "page": [896, 1344]}
        self.assertFalse(engine.Engine.may_retry(j))
        g = engine.Engine.behind({"13": {"inputs": {"model": ["3", 0], "cfg": 5.5}}, "15": {"inputs": {"image": ["29", 0]}}, "37": {}}, j)
        self.assertNotIn("15", g)
        self.assertEqual((g["37"]["class_type"], g["37"]["inputs"]["images"]), ("SaveImage", ["29", 0]))
        self.assertTrue(engine.Engine.may_retry({"mode": "new", "scene": "", "crop": False}))
        self.assertFalse(engine.Engine.may_retry({"mode": "new", "scene": "", "crop": True}))

    def test_scenic(self):
        import wear
        from PIL import Image
        self.assertTrue(wear.scenic(Image.new("RGB", (300, 400), (40, 90, 160))))
        self.assertFalse(wear.scenic(Image.new("RGB", (300, 400), "white")))
        self.assertFalse(wear.scenic(Image.new("RGBA", (300, 400), (40, 90, 160, 0))))


class AnimationPrompts(unittest.TestCase):
    LOOK = "orange hair, ponytail, holding a lantern, standing, red coat, white shirt, boots"

    def test_from_the_picture(self):
        """Looks, what she holds, steps in order and a change of the face, also when the prompt does not say what happens."""
        import wan
        text = wan.write(known=self.LOOK, clothes=["red coat", "white shirt", "boots"], loop=False)
        for part in ("An adult woman with an orange ponytail", "wearing a red coat, a white shirt and boots", "is standing", "holding a lantern", "First, she", "Then she", "Finally, "):
            self.assertIn(part, text)
        self.assertEqual(text, wan.write(known=self.LOOK, clothes=["red coat", "white shirt", "boots"], loop=False))
        self.assertGreater(len({wan.write(known=self.LOOK, pick=n) for n in range(12)}), 3)

    def test_length_and_own_words(self):
        import wan
        short, long = (wan.write(known=self.LOOK, seconds=n) for n in (2, 5))
        self.assertLess(len(short.split()), len(long.split()))
        self.assertLessEqual(len(wan.write(known=self.LOOK, clothes=["red coat", "white shirt", "boots"], seconds=5, room=70).split()), 70)
        own = wan.write(idea="She waves at the viewer.", known=self.LOOK)
        self.assertIn("She waves at the viewer.", own)
        self.assertEqual(wan.write(idea=own, known=self.LOOK), own)

    def test_reads_well(self):
        import wan
        for known in ("red hair, hair bun, sitting, holding up a beaker", "black hair, determined", "", "blue hair, looking back, white jacket"):
            text = wan.write(known=known)
            for bad in (",,", "  ", " ,", "{", "of strands"):
                self.assertNotIn(bad, text)
        self.assertIn("holding a beaker", wan.write(known="red hair, hair bun, sitting, holding up a beaker"))

    def test_scores(self):
        import wan
        self.assertIn("motion score: 3.0", wan.scores("She dances on the spot."))
        self.assertIn("motion score: 2.5", wan.scores("She sleeps."))
        self.assertIn("motion score: 3.0", wan.scores("She waves."))


class AnimationLoras(unittest.TestCase):
    def test_names(self):
        import loras
        for name, want in {"Spin_high_noise.safetensors": "high", "12Low noise-Wind.safetensors": "low", "WindHighWan2_2.safetensors": "high", "Walk-22-L-e8.safetensors": "low", "Turn_HN_75.safetensors": "high",
                           "slow_motion.safetensors": "", "highlight.safetensors": "", "Flower glow.safetensors": ""}.items():
            self.assertEqual(loras.half(name)[0], want, name)

    def test_each_half_gets_its_own_file(self):
        import loras
        old = loras.files
        loras.files = lambda kind="sdxl": dict.fromkeys(["12High noise-Wind.safetensors", "40Low noise-Wind.safetensors", "Spin.safetensors", "Jump_low_noise.safetensors"] if kind == "wan" else [], "")
        try:
            got = loras.pairs()
            self.assertEqual(sorted(got), ["12High noise-Wind.safetensors", "Jump_low_noise.safetensors", "Spin.safetensors"])
            g = {n: {"class_type": "UNETLoader", "inputs": {}} for n in "12"}
            g.update({"5": {"class_type": "M", "inputs": {"model": ["1", 0]}}, "6": {"class_type": "M", "inputs": {"model": ["2", 0]}}})
            loras.put_video(g, {"loras": [{"file": f, "strength": .8, "words": ""} for f in sorted(got)]})

            def chain(node):
                out, n = [], g[node]["inputs"]["model"][0]
                while g[n]["class_type"] != "UNETLoader":
                    out.append(g[n]["inputs"]["lora_name"])
                    n = g[n]["inputs"]["model"][0]
                return n, out[::-1]
            self.assertEqual(chain("5"), ("1", ["12High noise-Wind.safetensors", "Spin.safetensors"]))
            self.assertEqual(chain("6"), ("2", ["40Low noise-Wind.safetensors", "Jump_low_noise.safetensors", "Spin.safetensors"]))
        finally:
            loras.files = old


class Deleting(unittest.TestCase):
    A, B, C = "medieval/Vera_Lindqvist/sfw/Vera_Lindqvist_sfw_medieval_00001_.png", "beach/Vera_Lindqvist/sfw/Vera_Lindqvist_sfw_beach_00001_.png", "medieval/Ada_Thorn/sfw/Ada_Thorn_sfw_medieval_00001_.png"

    def setUp(self):
        import sheets
        from PIL import Image
        self.d = tempfile.TemporaryDirectory()
        self.lib = os.path.join(self.d.name, "library")
        real = store.settings()
        for p in (mock.patch.object(store, "DATA", os.path.join(self.d.name, "data")), mock.patch.object(store, "settings", lambda: {**real, "library": self.lib})):
            p.start()
            self.addCleanup(p.stop)
        for f in (self.A, self.B, self.C):
            os.makedirs(os.path.dirname(self.at(f)), exist_ok=True)
            Image.new("RGBA", (40, 60), (200, 30, 30, 255)).save(self.at(f))
        store.library_changed()
        self.addCleanup(store.library_changed)
        self.sheet = sheets.save({"name": "One", "slots": [{"sticker": self.C}, {"sticker": self.A}]})["id"]

    def tearDown(self):
        self.d.cleanup()

    def at(self, f):
        return os.path.join(self.lib, *f.split("/"))

    def on(self):
        import sheets
        return [x and x["sticker"] for x in sheets.get(self.sheet)["slots"][:2]]

    def test_pictures(self):
        import care
        r = care.delete([self.A, self.B])
        self.assertEqual((r["n"], len(r["stay"])), (1, 1))  # one is on a sheet
        self.assertTrue(os.path.isfile(self.at(self.A)) and not os.path.isfile(self.at(self.B)))
        r = care.delete([self.A], off_sheets=True)
        self.assertEqual(self.on(), [self.C, None])
        care.undo_delete(r["kept"])
        self.assertEqual(self.on(), [self.C, self.A])
        self.assertTrue(os.path.isfile(self.at(self.A)))
        r = care.delete([self.C], off_sheets=True, good=True)
        self.assertEqual((r["n"], r["kept"]), (1, []))
        self.assertNotIn("Ada Thorn", [x["name"] for x in care.removed()])

    def test_a_character(self):
        import care
        here = lambda: "Vera Lindqvist" in store.people_of(store.current())
        everybody = {n: {} for n in ("Vera Lindqvist", "Ada Thorn")}
        with mock.patch.object(mix, "data", lambda: type("D", (), {"people": everybody})()):
            self.assertTrue(here())
            r = care.delete([], "Vera Lindqvist", off_sheets=True)
            self.assertEqual(r["n"], 2)
            self.assertFalse(here())
            self.assertTrue(store.stranger("Vera Lindqvist"))  # the name is free for somebody new
            self.assertIn("Ada Thorn", store.people_of(store.current()))
            self.assertTrue(os.path.isfile(self.at(self.C)))
            care.undo_delete(r["kept"], "Vera Lindqvist")
            self.assertTrue(here())
            self.assertEqual(self.on(), [self.C, self.A])
            care.delete([], "Vera Lindqvist", off_sheets=True)
            care.put_back([x["f"] for x in care.removed()][:1])  # one picture is back, so is she
            self.assertTrue(here())
            care.delete([], "Vera Lindqvist", off_sheets=True)
            store.add_person("Vera Lindqvist", True)
            self.assertTrue(here())


class EmptyStart(unittest.TestCase):
    def test_a_new_install_has_nobody(self):
        was = store.DATA, store.settings()["library"]
        with tempfile.TemporaryDirectory() as d:
            try:
                store.DATA = os.path.join(d, "data")
                name = next(iter(mix.data().people))
                self.assertTrue(store.start_empty())
                self.assertEqual([len(store.people_of({**x, "path": d})) for x in store.libraries()], [0] * len(store.libraries()))
                self.assertTrue(store.stranger(name))
                store.add_person(name, False)
                self.assertEqual(list(store.people_of(store.libraries()[0])), [name])
                self.assertFalse(store.stranger(name))
                self.assertFalse(store.start_empty())
                store.set_people("", "*")
                self.assertGreater(len(store.people_of(store.libraries()[0])), 2000)
            finally:
                store.DATA = was[0]

    def test_who_used_it_before_keeps_everybody(self):
        was = store.DATA
        with tempfile.TemporaryDirectory() as d:
            try:
                store.DATA = d
                os.makedirs(os.path.join(d, "heads"))
                self.assertFalse(store.start_empty())
                self.assertGreater(len(store.people_of(store.libraries()[0])), 2000)
            finally:
                store.DATA = was


class Pieces(unittest.TestCase):
    """Prompts are chosen from lists of tags, and how a saved character looks stays the same."""

    def test_adult_female_or_adult_male_in_every_prompt(self):
        for text, common, word, other in (("red hair, smile", "", "adult female", "adult male"), ("red hair", "1girl, solo, masterpiece", "adult female", "adult male"), ("adult female, red hair", "{sticker}", "adult female", "adult male"),
                                          ("adult man, male focus, brown hair", store.COMMON, "adult male", "adult female"), ("adult male, beard", "", "adult male", "adult female")):
            full = store.final_prompt(text, common, "")[0]
            self.assertEqual((full.count(word), full.count(other)), (1, 0), full)
        self.assertTrue(store.man("adult male, beard"))
        self.assertFalse(store.man("adult female, red hair"))

    def test_own_clothes_go_together_with_the_theme(self):
        was = "adult woman, red hair, smile, white shirt, brown vest, blue skirt, black boots, straw hat"
        on = lambda mine, text=was: pick.words(pick.put_on(text, mine, "pirate", "sfw"))
        self.assertEqual(pick.put_on(was, "", "pirate", "sfw"), was)
        self.assertEqual(on("(red boots:1.2)"), ["adult woman", "red hair", "smile", "white shirt", "brown vest", "blue skirt", "straw hat", "(red boots:1.2)"])
        self.assertEqual(on("green dress"), ["adult woman", "red hair", "smile", "brown vest", "black boots", "straw hat", "green dress"])
        self.assertEqual(on("scarf"), [*pick.words(was), "scarf"])
        self.assertEqual(on("red boots", ", ".join(on("red boots"))), on("red boots"))  # a second time changes nothing
        half = on("grey hoodie", "adult woman, blue dress, black boots")  # the dress goes, so the theme brings something for the legs
        self.assertNotIn("blue dress", half)
        self.assertEqual(sum(pick.place(x) == "bottom" for x in half), 1, half)

    def test_every_listed_tag_goes_to_its_own_piece(self):
        for man in (False, True):
            for part, rows in pick.groups("fantasy", "sfw", man).items():
                for g in rows:
                    self.assertTrue(g["tags"], g["name"])
                    for x in g["tags"]:
                        self.assertNotRegex(x, store.YOUNG)
                        if not g["key"] or part == "look":
                            self.assertEqual(pick.sort(x), part, x)

    def test_nothing_gets_lost(self):
        for i in range(40):
            p = mix.mix("", "pirate", "sfw", f"auto:{i}", store.choose(store.LOOK))["prompt"]
            c = pick.cut(p, "pirate", "sfw")
            self.assertEqual(sorted(x for k in (*pick.PARTS, "always") for x in c[k]), sorted(set(x for x in pick.words(p) if x not in pick.WHO)))
            self.assertTrue(c["clothes"] and c["look"])

    def test_influence(self):
        c = pick.cut("adult woman, (red hair:1.2), green eyes, (holding sword:0.8), (smile:1.4), red coat, (sparkle:1.2), holding bow \\(weapon\\)")
        self.assertEqual((c["look"], c["actions"], c["pose"], c["clothes"], c["special"]), (["(red hair:1.2)", "green eyes"], ["(holding sword:0.8)", "holding bow \\(weapon\\)"], ["(smile:1.4)"], ["red coat"], ["(sparkle:1.2)"]))
        self.assertEqual(mix.split("(red hair:1.2), standing")[0], "(red hair:1.2)")
        self.assertEqual(pick.cut("making a coral necklace, string bikini")["actions"], ["making a coral necklace"])

    def test_the_optional_prompts_need_a_yes_and_the_right_file(self):
        before = store.ratings()
        with mock.patch.object(packs.urllib.request, "urlopen", return_value=io.BytesIO(b"something else")) as web:
            with self.assertRaises(store.Problem):
                packs.get_extra(None)
            web.assert_not_called()
            with self.assertRaises(store.Problem):
                packs.get_extra(True)
        self.assertEqual(store.ratings(), before)

    def test_the_fingerprint_is_that_of_the_zip(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "optional-prompts-18plus", "SpaceLemon-optional-prompts-18plus.zip"), "rb") as h:
            raw = h.read()
        self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest()), (packs.EXTRA["size"], packs.EXTRA["sha256"]))

    def test_random_tags_fit_the_theme_and_rating(self):
        for theme, man in (("fantasy", False), ("pirate", True)):
            for part, keys in (("pose", ("poses", "arms", "views", "faces")), ("actions", ("actions",)), ("special", ("details", "props", "roles"))):
                mine = {x for kind, n in (("theme", theme), ("rating", "sfw")) for k in keys for x, v in rules.rules(kind, n, man).get(k, {"terms": {}})["terms"].items() if v}
                if man:  # and what anybody can do in this theme
                    mine |= {x for k in keys if k in ("actions", "props") for x in rules.rules("theme", theme, False)[k]["terms"] if not store.NOT_HIS.match(x)}
                seen, now = set(), ""
                for i in range(25):
                    got = pick.draw(part, theme, "sfw", man, now, seed=i)
                    self.assertTrue(got and set(got) <= mine, (part, got))
                    now = ", ".join(got)
                    seen.add(now)
                self.assertGreater(len(seen), 3)
        with self.assertRaises(store.Problem):
            pick.draw("look", "fantasy", "sfw", False)

    def test_intimate_details_describe_the_body(self):
        for x in ("excessive pubic hair", "puffy nipples", "(large areolae:1.1)", "wide hips", "dark brown nipples", "very long pubic hair"):
            self.assertTrue(pick.bodily(x), x)
        self.assertEqual({pick.body_part(x) for x in ("puffy nipples", "large nipple", "(dark nipples:1.1)")}, {"nipple"})
        self.assertEqual(pick.body_part("round ass"), pick.body_part("big butt"))
        self.assertEqual(pick.body_part("excessive pubic hair"), "pubic hair")
        for x in ("pubic hair", "nipples", "navel", "nipples through clothes", "wet skin", "spread thighs", "glowing skin", "breasts out", "bouncing breasts", "red dress"):
            self.assertFalse(pick.bodily(x), x)

    def test_intimate_details_only_for_r_and_18(self):
        rule = lambda kind, name, man=False: {k: {"on": True, "rare": 0, "terms": {}, "force": {}} for k in ("details", "props", "roles", "actions", "poses", "arms", "views", "faces")} | ({"details": {"on": True, "rare": 0, "terms": {"small navel": 2, "small navel peek": 2}, "force": {}}} if kind == "rating" else {})
        with mock.patch.object(pick.rules, "rules", rule), mock.patch.object(pick.rules, "used_in", lambda theme, man=False: set()), mock.patch.object(pick.store, "themes", lambda: ["fantasy"]), mock.patch.object(pick.store, "ratings", lambda: ["sfw", "nsfw", "nsfw+", "nsfw++"]):
            self.assertEqual(pick.cut("small navel, small navel peek", "fantasy", "nsfw+")["intimate"], ["small navel"])  # a part of the body, not what the clothes do
            self.assertEqual(pick.cut("small navel", "fantasy", "nsfw")["special"], ["small navel"])
            self.assertEqual([g["tags"] for g in pick.groups("fantasy", "nsfw++", False)["intimate"]], [["small navel"]])
            self.assertIn(["small navel peek"], [g["tags"] for g in pick.groups("fantasy", "nsfw++", False)["special"]])
            self.assertEqual(pick.groups("fantasy", "nsfw", False)["intimate"], [])
        self.assertRaises(store.Problem, pick.draw, "intimate", "fantasy", "sfw", False)
        many = {"small navel": 2, "puffy nipples": 2, "large nipples": 2, "dark nipples": 2, "round butt": 2}
        rule2 = lambda kind, name, man=False: {k: {"on": True, "rare": 0, "terms": {}, "force": {}} for k in ("details", "props", "roles", "actions", "poses", "arms", "views", "faces")} | ({"details": {"on": True, "rare": 0, "terms": many, "force": {}}} if kind == "rating" else {})
        with mock.patch.object(pick.rules, "rules", rule2), mock.patch.object(pick.store, "themes", lambda: ["fantasy"]), mock.patch.object(pick.store, "ratings", lambda: ["sfw", "nsfw", "nsfw+", "nsfw++"]):
            for i in range(20):
                got = pick.draw("intimate", "fantasy", "nsfw++", False, seed=i, many=4)
                self.assertEqual(sum("nipples" in x for x in got), 1, got)

    def test_always_tags_have_no_box(self):
        rule = lambda kind, name, man=False: {k: {"on": True, "rare": 0, "terms": {}, "force": {}} for k in ("details", "props", "roles", "actions", "poses", "arms", "views", "faces", "world")} | ({"world": {"on": True, "rare": 0, "terms": {"(pirate:1.3)": 4, "tricorne": 4}, "force": {}}} if kind == "theme" else {})
        with mock.patch.object(pick.rules, "rules", rule), mock.patch.object(pick.store, "themes", lambda: {"pirate": ""}), mock.patch.object(pick.store, "ratings", lambda: ["sfw"]):
            got = pick.cut("adult woman, (pirate:1.3), tricorne, smile, standing", "pirate", "sfw")
        self.assertEqual(got["always"], ["(pirate:1.3)", "tricorne"])
        self.assertNotIn("tricorne", got["clothes"] + got["special"] + got["look"])

    def test_library_is_read_again_after_a_change(self):
        calls = []
        with mock.patch.object(store, "_read_library", lambda: calls.append(1) or [{"f": "a.png", "theme": "t"}]), mock.patch.object(store, "settings", lambda: {"library": "x"}), mock.patch.object(store, "known", lambda: ["sfw"]):
            store.library_changed()
            a = store.library()
            a[0]["f"] = "changed by the caller"
            self.assertEqual(store.library()[0]["f"], "a.png")  # a copy each time, and read once
            self.assertEqual(len(calls), 1)
            store.library_changed()
            store.library()
            self.assertEqual(len(calls), 2)
        store.library_changed()

    def test_special_attributes_fit_the_theme(self):
        rating = {k: {"on": True, "rare": 0, "terms": {}, "force": {}} for k in ("details", "clothes", "actions", "poses", "arms", "views", "faces")}
        rating["details"]["terms"] = {"bikini pull": 2, "nun cosplay": 2, "underboob": 2}
        with mock.patch.object(rules, "rules", lambda kind, name, man=False: rating), mock.patch.object(rules.store, "themes", lambda: {"medieval": "", "beach": ""}), mock.patch.object(rules, "used_in", lambda theme, man=False: {"underboob", "bikini pull"} if theme == "beach" else {"underboob"}):
            self.assertEqual(set(rules.fitting("medieval", "nsfw")["details"]["terms"]), {"underboob"})
            self.assertEqual(set(rules.fitting("beach", "nsfw")["details"]["terms"]), {"bikini pull", "underboob"})
        self.assertFalse(rules.worn_with("bikini pull", "nun habit, long dress"))
        self.assertTrue(rules.worn_with("bikini pull", "red bikini"))
        self.assertIn("eyepatch", rules.theme_tags("pirate")["props"])
        for theme, v in rules._theme_tags(0).items():
            for x in v["roles"] + v["props"]:
                self.assertFalse(store.YOUNG.search(x), x)
        self.assertEqual(rules.ORDER[:3], ("world", "roles", "clothes"))

    def test_extras(self):
        self.assertEqual(pick.with_extras("red hair, smile, red coat", "holding lantern, (smile:1.2), Holding Lantern"), "red hair, red coat, Holding Lantern, (smile:1.2)")
        self.assertEqual(pick.with_extras("red hair, smile", ""), "red hair, smile")
        self.assertEqual(pick.there("(holding lantern:1.3), black cat", "red hair, holding lantern"), ["(holding lantern:1.3)"])
        self.assertTrue(any(x["tag"] == "freckles" for x in pick.find("look", "freckles")))
        self.assertTrue(any(x["tag"] == "lantern" for x in pick.find("extras", "lantern")))

    def test_every_look_has_a_skin_tone(self):
        tones = {"pale skin", "fair skin", "tan", "dark skin"}
        self.assertEqual(mix.toned("adult woman, red hair"), "adult woman, red hair, fair skin")
        for had in ("red hair, (dark skin:1.1)", "red hair, tan", "red hair, dark-skinned female", "green skin, horns", "fox ears, body fur", ""):
            self.assertEqual(mix.toned(had), had)
        self.assertTrue(mix.toned("red hair, shiny skin").endswith("fair skin"))
        self.assertTrue(mix.toned("red hair, tan lines").endswith("fair skin"))
        self.assertIn(pick.words(pick.toned("red hair, blue eyes"))[-1], tones)
        self.assertEqual(pick.toned("red hair, blue eyes", "red hair, tan, dress"), "red hair, blue eyes, tan")
        for man in (False, True):
            for _ in range(30):
                self.assertEqual(sum(x in tones for x in pick.words(pick.complete("red hair", man))), 1)
                self.assertIn("dark skin", pick.words(pick.complete("dark skin", man)))
        self.assertEqual(pick.sort("fair skin"), "look")

    def test_every_theme_has_words_that_nobody_sees(self):
        every = rules._theme_words(0)
        self.assertEqual(set(every), set(rules._theme_tags(0)))
        tags = {rules.same(x) for v in rules._theme_tags(0).values() for x in v["roles"] + v["props"]}
        for theme, words in every.items():
            self.assertTrue(4 <= len(words) <= 8, theme)
            for x in words:
                self.assertFalse(store.YOUNG.search(x) or store.PLACE.match(x) or store.level(x) or style.CHIBI.search(x) or rules.same(x) in tags or re.search(r"[,()\[\]:|{}]|\b(?:hair|eyes|skin|breasts?|background)\b", x), x)
                self.assertEqual(store._unframed(x), x)
        full = "(1girl, solo:1.2), adult female, adult woman, red hair, pirate, masterpiece, best quality"
        got = rules.with_feel(full, "pirate")
        self.assertTrue(got.startswith("(1girl, solo:1.2), adult female, adult woman, red hair, pirate, (" + every["pirate"][0]))
        self.assertTrue(got.endswith(", masterpiece, best quality"))
        self.assertEqual(rules.with_feel(got, "pirate"), got)
        self.assertEqual(rules.with_feel(full, "a theme of my own"), full)
        self.assertTrue(rules.with_feel("adult man, red hair", "pirate").startswith("adult man, red hair, ("))

    def test_theme_words_are_only_in_what_the_engine_gets(self):
        word, seen = rules._theme_words(0)["pirate"][0], []
        e = main.eng.Engine.__new__(main.eng.Engine)
        e.plan = lambda j: seen.append((j["full"], (j.get("duo") or {}).get("full"))) or {}
        base = {"theme": "pirate", "rating": "sfw", "phase": "draft", "full": "adult woman, red hair, masterpiece", "full_negative": "bad"}
        with mock.patch.object(main.eng.loras, "chosen", lambda kind=None: []), mock.patch.object(main.eng.loras, "put", lambda g, j: g):
            for more, there in (({}, True), ({"kind": "wall"}, True), ({"duo": {"full": "adult man, masterpiece"}}, True), ({"kind": "card"}, False), ({"kind": "wall", "whole": True}, False), ({"group": [{}], "whole": True}, False), ({"kind": "wear"}, False)):
                j = {**base, **more}
                was = json.dumps(j, sort_keys=True)
                e.build(j)
                j.pop("loras")
                self.assertEqual(json.dumps(j, sort_keys=True), was)  # nothing stays in the job, so nothing is saved or shown
                self.assertEqual(word in seen[-1][0], there, more)
                if j.get("duo"):
                    self.assertIn(word, seen[-1][1])

    def test_intimate_details_go_into_pictures_above_pg(self):
        with mock.patch.object(mix, "intimate_for", lambda name, rating, man=False, new="": ["small navel", "(freckled skin:0.8)"] if rating != "sfw" and name == "Ann Reed" else []):
            self.assertEqual(mix.with_intimate("adult woman, red hair", "Ann Reed", "nsfw"), "adult woman, red hair, (small navel:1.2), (freckled skin:0.8)")
            self.assertEqual(mix.with_intimate("adult woman, small navel, red hair", "Ann Reed", "nsfw"), "adult woman, red hair, (small navel:1.2), (freckled skin:0.8)")
            again = mix.with_intimate("adult woman, (small navel:1.4), red hair", "Ann Reed", "nsfw")
            self.assertEqual(again, "adult woman, (small navel:1.4), red hair, (freckled skin:0.8)")
            self.assertEqual(mix.with_intimate(again, "Ann Reed", "nsfw"), again)
            self.assertEqual(mix.with_intimate("adult woman, red hair", "Ann Reed", "sfw"), "adult woman, red hair")
            self.assertEqual(mix.with_intimate("adult woman", "Bea Holt", "nsfw"), "adult woman")

    def test_only_the_body_is_an_intimate_detail(self):
        self.assertEqual(pick.only_bodily("wide hips, red dress, (small navel:1.3), waving, wide hips, blue hair, navel, black cat"), ["wide hips", "(small navel:1.3)"])
        self.assertEqual(pick.only_bodily(None), [])
        for q in ("wide", "hair", "red", "small"):
            self.assertTrue(all(pick.bodily(x["tag"]) for x in pick.find("intimate", q)))
        self.assertIn("wide hips", [x["tag"] for x in pick.find("intimate", "wide")])

    def test_every_box_takes_its_own_tags(self):
        right = {"look": "red hair, freckles, cat ears, wide hips, tattoo", "clothes": "red boots, space helmet, neon jacket with lights, sunglasses, glasses, crown", "pose": "sitting, smile, from behind, crossed arms, dynamic pose, cowboy shot, running",
                 "actions": "reading, holding lantern, dancing, running", "intimate": "wide hips, small navel", "extras": "black cat, sparkle, umbrella, a big red balloon, backlighting"}
        for part, text in right.items():
            self.assertEqual(pick.sift(part, text), {"names": pick.words(text), "home": {}}, part)
        self.assertEqual(pick.sift("extras", "red hair, red boots, sitting, reading, small navel, black cat"),
                         {"names": ["black cat"], "home": {"red hair": "look", "red boots": "clothes", "sitting": "pose", "reading": "actions", "small navel": "intimate"}})
        for part in ("look", "clothes", "pose", "actions", "intimate"):
            self.assertEqual(pick.sift(part, "black cat"), {"names": [], "home": {"black cat": "extras"}})
        self.assertEqual(pick.sift("every", "smile, reading, black cat, red hair, red boots, small navel")["names"], ["smile", "reading", "black cat"])
        self.assertEqual(pick.sift("vary", "smile, reading, black cat, red hair, red boots, small navel")["names"], ["smile", "reading", "black cat", "red boots"])

    def test_every_offered_tag_may_be_chosen(self):
        for theme in ("fantasy", "pirate", "scifi"):
            own = pick._own(theme, "sfw")
            for man in (False, True):
                for part, rows in pick.groups(theme, "sfw", man).items():
                    for g in rows:
                        for x in g["tags"]:
                            self.assertTrue(pick.allowed("extras" if part == "special" else part, x, own), (part, x))

    def test_intimate_details_are_saved_once(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(mix, "_intimate_file", lambda: os.path.join(t, "i.json")), mock.patch.object(mix, "data", lambda: mock.Mock(people={"Ann Reed": {}})):
            mix.learn("Ann Reed", "fantasy", "nsfw+", "red hair", close="wide hips")
            self.assertEqual(mix.intimate("Ann Reed"), ["wide hips"])
            mix.learn("Ann Reed", "fantasy", "nsfw+", "red hair", close="small navel")
            self.assertEqual(mix.intimate("Ann Reed"), ["wide hips"])

    def test_new_characters_get_details_at_random(self):
        with mock.patch.object(pick, "draw", lambda *a, **k: ["(small navel:1.3)", "freckled skin"]):
            self.assertEqual(pick.born("fantasy", False), "small navel, freckled skin")
        seen = []
        with mock.patch.object(pick, "draw", lambda part, theme, rating, man, **k: seen.append(rating) or []):  # the rating of the first picture decides, when it is R or 18+
            for x in ("sfw", "nsfw", "nsfw+", "nsfw++"):
                pick.born("fantasy", False, x)
        self.assertEqual(seen, ["+", "+", "nsfw+", "nsfw++"])
        with mock.patch.object(store, "ratings", lambda: ["sfw", "nsfw"]):  # without R and 18+ there are none
            self.assertEqual(pick.born("fantasy", False), "")

    def test_intimate_details_stay_with_the_character(self):
        terms = {"sfw": {}, "nsfw": {"zz mild": 1}, "nsfw+": {"zz mild": 1, "zz more": 1}, "nsfw++": {"zz more": 1, "zz most": 2}}
        rule = lambda kind, name, man=False: {"details": {"on": True, "rare": 0, "terms": terms[name], "force": {}}}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(mix.store, "settings", lambda: {"prompts": t}), mock.patch.object(mix.store, "ratings", lambda: list(terms)), mock.patch.object(mix.rules, "rules", rule):
            mix.keep_intimate("Ann Reed", "zz mild, zz more, zz most, zz own, schoolgirl")
            self.assertEqual(mix.intimate("Ann Reed"), ["zz mild", "zz more", "zz most", "zz own"])
            self.assertEqual(mix.intimate_for("Ann Reed", "sfw"), [])
            self.assertEqual(mix.intimate_for("Ann Reed", "nsfw"), [])  # only R and 18+
            self.assertEqual(mix.intimate_for("Ann Reed", "nsfw+"), ["zz mild", "zz more", "zz own"])
            self.assertEqual(mix.intimate_for("Ann Reed", "nsfw++"), ["zz more", "zz most", "zz own"])
            mix.rename_intimate("ann reed", "Ann Hale")
            self.assertEqual(mix.intimate("Ann Reed"), [])
            self.assertEqual(len(mix.intimate("Ann Hale")), 4)

    def test_random_tags_leave_the_body_alone(self):
        for theme in ("mythic", "fantasy", "beastkin"):
            for part in ("actions", "special"):
                for i in range(15):
                    try:
                        got = pick.draw(part, theme, "sfw", False, seed=i, many=3)
                    except store.Problem:
                        continue
                    self.assertFalse([x for x in got if pick.BODY.search(x)], (theme, part, got))
        for x in ("fins", "mythic harpy", "fox ears", "black wings", "mythic cyclops"):
            self.assertTrue(pick.BODY.search(x), x)
        for x in ("holding sword", "mythic goddess of war", "smile", "sparkle", "crown"):
            self.assertFalse(pick.BODY.search(x), x)

    def test_as_many_random_tags_as_wanted(self):
        for theme, man in (("fantasy", False), ("beach", True), ("contemporary", False)):
            for part, most in pick.MOST.items():
                if part == "intimate":  # only for R and 18+
                    continue
                for many in range(1, 8):
                    for i in range(6):
                        got = pick.draw(part, theme, "sfw", man, seed=i, many=many)
                        self.assertEqual(len({rules.same(x) for x in got}), len(got))
                        self.assertTrue(1 <= len(got) <= min(many, most), (part, many, got))
                        if many <= 3 or part != "pose":
                            self.assertTrue(1 <= len(got) <= min(many, most), (theme, part, many, got))  # fewer when the theme has no more that fit
                        roles = {x for x, v in rules.rules("theme", theme, man)["roles"]["terms"].items() if v}
                        self.assertLessEqual(len(roles & set(got)), 1)
        self.assertFalse(pick._beside("faces", "light smile", [("faces", "grin")]))
        self.assertTrue(pick._beside("faces", "closed eyes", [("faces", "grin")]))
        self.assertFalse(pick._beside("arms", "hand on own hip", [("arms", "hugging own legs")]))
        self.assertTrue(pick._beside("arms", "hand on own hip", [("arms", "hand in own hair")]))

    def test_build_tags_are_a_look(self):
        self.assertEqual(pick.sort("gigantic breasts"), "look")

    def test_spread_shares_the_tags_out(self):
        names = ["A", "B", "C", "D", "E", "F"]
        got = pick.spread("red hair, blonde hair, black hair, green eyes", names, False, random.Random(3))
        hairs = [next(c for c in ("red hair", "blonde hair", "black hair") if c in got[n]) for n in names]
        self.assertEqual(sorted(hairs), sorted(["red hair", "blonde hair", "black hair"] * 2))  # each twice, in turn
        for n in names:
            self.assertIn("green eyes", got[n])  # alone in its group: everybody
            self.assertEqual(sum(c in got[n] for c in ("red hair", "blonde hair", "black hair")), 1)
            self.assertTrue(got[n].startswith("adult woman"))

    def test_rivals_are_drafts_of_a_new_character_with_another_look(self):
        a = {"id": "a", "title": "Nova Quill", "prompt": "adult woman, red hair, green eyes, smile, sitting", "look": "adult woman, red hair, green eyes"}
        b = {"id": "b", "title": "nova quill", "prompt": "adult woman, blue hair, green eyes, standing", "look": ""}
        c = {"id": "c", "title": "Nova Quill", "prompt": "adult woman, red hair, green eyes, running, red coat", "look": ""}  # same look, another theme
        d = {"id": "d", "title": "Nova Quill", "kind": "anim", "prompt": "blue hair"}
        e = {"id": "e", "title": "Other One", "prompt": "adult woman, blue hair"}
        self.assertEqual(pick.rivals(a, [a, b, c, d, e]), ["b"])
        self.assertEqual(pick.rivals(d, [a, b, c, d, e]), [])

    def test_same_for_all_keeps_one_hair_colour(self):
        got = pick.complete("red hair, blonde hair", False)
        self.assertIn("blonde hair", got)
        self.assertNotIn("red hair", got)
        self.assertIn("(red hair:1.2)", store.final_prompt("(red hair:1.2), green eyes", "", "")[0])

    def test_clothes_of_a_saved_outfit_stay_together(self):
        self.assertEqual(pick.cut("red hair, smile, green thing, gold sun", garment="green thing, gold sun")["clothes"], ["green thing", "gold sun"])

    def test_the_look_is_held(self):
        out = pick.hold("blue hair, red eyes, pointy ears, red coat, smile", "adult woman, (red hair:1.2), green eyes")
        self.assertEqual(out, "adult woman, (red hair:1.2), green eyes, pointy ears, red coat, smile".replace("adult woman", "red coat, adult woman").replace("ears, red coat", "ears"))
        self.assertIn("male focus", pick.hold("blue hair, smile", "adult man, male focus, black hair"))

    def test_a_look_needs_hair_and_eyes(self):
        for bad in ("", "red hair", "green eyes", "long hair, hair between eyes", "freckles"):
            with self.assertRaises(store.Problem, msg=bad):
                pick.check_look(bad)
        for good in ("red hair, green eyes", "(red hair:1.2), (green eyes:0.8)", "bald, brown eyes"):
            pick.check_look(good)

    def test_random_look_is_made_of_listed_tags(self):
        for look, man in ((store.LOOK, False), (store.LOOK_MAN, True)):
            listed = {x for g in pick.groups("", "", man)["look"] for x in g["tags"]}
            for _ in range(60):
                x = store.choose(look)
                pick.check_look(x)
                self.assertFalse([y for y in pick.words(x) if y not in listed and y not in pick.WHO])

    def test_random_tags_for_several_new_ones(self):
        for man in (False, True):
            listed = {x for g in pick.groups("", "", man)["look"] for x in g["tags"]}
            for _ in range(30):
                same = pick.together("same", man)
                self.assertEqual((len(same), len({pick._group(x) for x in same})), (3, 3), same)
                deal = pick.together("spread", man)
                count = lambda g: sum(pick._group(x) == g for x in deal)
                self.assertEqual([count(g) for g, _ in pick.SHARED], [n for _, n in pick.SHARED], deal)
                self.assertEqual(len(set(deal)), len(deal))
                self.assertLessEqual({*same, *deal}, listed)
                self.assertFalse(set(deal) & set(pick.together("spread", man, ", ".join(deal))) - {x for x in deal if pick._group(x) == "build"})
                people = pick.spread(", ".join(deal), ["A", "B", "C"], man)
                self.assertEqual(len({next(x for x in pick.words(p) if pick._group(x) == "hair") for p in people.values()}), 3)

    def test_many_new_ones_share_what_was_chosen(self):
        for man in (False, True):
            for _ in range(30):
                got = pick.words(pick.complete("(red hair:1.2), glasses", man))
                self.assertIn("(red hair:1.2)", got)
                self.assertEqual(sum(bool(pick.HAIR.search(pick.bare(x))) for x in got), 1)
                pick.check_look(", ".join(got))
                self.assertEqual(store.man(", ".join(got)), man)

    def test_search_stays_in_its_piece(self):
        self.assertIn("red hair", [x["tag"] for x in pick.find("look", "red ha")])
        self.assertFalse([x for x in pick.find("special", "hair") if pick.sort(x["tag"]) == "look"])
        self.assertFalse([x for x in pick.find("special", "child")])

    def test_saved_characters_are_locked(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "pirate", "Red_Tester", "sfw"))
            with mock.patch.object(store, "libraries", lambda: [{"id": "", "name": "x", "path": d}]):
                self.assertTrue(pick.locked("Red Tester"))
                self.assertFalse(pick.locked("Blue Tester"))
                self.assertFalse(pick.locked(""))

    def test_the_chosen_look_is_what_is_remembered(self):
        was, at = store.settings()["prompts"], tempfile.mkdtemp(dir=TMP.name)
        shutil.copytree(was, os.path.join(at, "p"))
        store.save_settings(prompts=os.path.join(at, "p"))
        self.addCleanup(store.save_settings, prompts=was)
        mix.learn("Pick Tester", "pirate", "sfw", "pointy ears, red hair, green eyes, smile, red coat", own="adult woman, (red hair:1.2), green eyes, fair skin")
        self.assertEqual(mix.person("Pick Tester")["look"], "adult woman, (red hair:1.2), green eyes, fair skin")


class Looks(unittest.TestCase):
    def test_random_look_has_no_clothes_or_pose(self):
        for look, man in ((store.LOOK, False), (store.LOOK_MAN, True)):
            for _ in range(60):
                x = store.choose(look)
                self.assertNotIn("{", x)
                self.assertEqual(set(x.split(', ')) - set(mix.look_of(x).split(', ')) - {'hairclip', 'hair ribbon', 'earrings', 'glasses', 'stud earrings'}, set())
                self.assertEqual(store.man(x), man)

    def test_look_of_a_whole_prompt(self):
        self.assertEqual(mix.look_of("{name}, black hair, green eyes, smile, red jacket, boots, standing"), "black hair, green eyes")


class Creating(unittest.TestCase):
    """Styles, two characters in a scene, and the character card."""

    ONE = "adult woman, long hair, red hair, orange eyes, blue jacket, brown pants, boots, standing, smile"
    MAN = "adult man, male focus, short hair, black hair, beard, white shirt, green vest, black pants"

    def test_styles(self):
        for k in style.STYLES:
            full, avoid = style.put(k, self.ONE, "blurry")
            self.assertNotEqual(full, self.ONE)
            self.assertIn("red hair", full)
            self.assertIn("blurry", avoid)
            self.assertTrue(os.path.isfile(os.path.join(style.PICTURES, k + ".jpg")), k)
        self.assertEqual(style.put("", self.ONE, "blurry"), (self.ONE, "blurry"))

    def test_chibi_is_pg_only(self):
        style.check("chibi", "sfw", self.ONE)
        for rating in ("nsfw", "nsfw+", "nsfw++"):
            with self.assertRaises(store.Problem):
                style.check("chibi", rating, self.ONE)
            with self.assertRaises(store.Problem):
                style.check("", rating, self.ONE + ", chibi")

    def other(self, man):
        return {"act": "holding hands", **duo.person(self.MAN if man else self.ONE.replace("red", "green"), "western", "sfw", False, "")}

    def test_two_keep_their_own_words(self):
        a, b, avoid = duo.words(self.ONE, "western", "sfw", self.other(False), "beach", "", "full", "blurry, 2girls")
        self.assertTrue("red hair" in a and "red hair" not in b and "green hair" in b and "green hair" not in a)
        for x in (a, b):
            self.assertIn("2girls", x)
            self.assertIn("beach", x)
            self.assertIn("holding hands", x)
        self.assertNotIn("2girls", avoid)
        self.assertIn("childlike", avoid)

    def test_two_counts(self):
        a, b, avoid = duo.words(self.ONE, "western", "sfw", self.other(True), "beach", "", "full", "blurry")
        self.assertTrue("1girl, 1boy" in a and "1girl, 1boy" in b and "2boys" in avoid)
        self.assertTrue("beard" in b and "beard" not in a)
        self.assertIn("2boys", duo.words(self.MAN, "western", "sfw", self.other(True), "beach", "", "full", "blurry")[0])

    def test_two_adults_only(self):
        with self.assertRaises(store.Problem):
            duo.words(self.ONE, "western", "sfw", {**self.other(False), "act": "playing with a child"}, "beach", "", "full", "")

    def test_card_words(self):
        self.assertEqual(card.words({"name": "Ada", "line": "Engineer", "profile": "Age: 27"})["name"], "Ada")
        with self.assertRaises(store.Problem):
            card.words({"name": "Ada", "line": "", "profile": "Age: 16"})


class Wardrobe(unittest.TestCase):
    def test_words(self):
        self.assertEqual(wardrobe.tags("red_kimono, gold obi, red kimono"), ["red kimono", "gold obi"])
        with self.assertRaises(store.Problem):
            wardrobe.tags("school uniform, little girl")

    def test_invented_clothes_are_only_clothes(self):
        for theme in ("fantasy", "gothic", "western"):
            for man in (False, True):
                words = wardrobe.invent(theme, man, "7").split(", ")
                self.assertGreater(len(words), 1)
                self.assertEqual(wear.parts(", ".join(words))[1], [])

    def test_other_clothes_in_a_prompt(self):
        got = wardrobe.put_on("red hair, blue eyes, black dress, high heels, smile, standing", "green cloak, brown boots")
        self.assertEqual(got, "red hair, blue eyes, smile, standing, green cloak, brown boots")
        self.assertEqual(wardrobe.undressed("1girl, {prompt}, (explorer:1.3), (hat, gloves:1.2), leather boots, earth tones"), "1girl, {prompt}, (explorer:1.3), earth tones")

    def test_switching_outfits(self):
        self.assertEqual(wardrobe.put_on("red hair, smile, blue coat, gold buttons", "red kimono", "blue coat, gold buttons"), "red hair, smile, red kimono")
        self.assertEqual(wardrobe.put_on("red hair, blue coat, gold buttons", "blue coat, gold buttons"), "red hair, blue coat, gold buttons")

    def test_saved_outfits_do_not_guide_automatic_ones(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            Image.new("RGB", (9, 9)).save(p)
            j = {"id": "a", "title": "Zed Quill", "theme": "gothic", "rating": "sfw", "status": "review", "made": 1, "prompt": "red hair, blue coat, boots"}
            found = lambda **more: len(wear.guides("Zed Quill", "gothic", [{**j, **more}], lambda _: p))
            self.assertEqual((found(), found(garment="x"), found(ref={"use": "both"}), found(ref={"use": "style"})), (1, 0, 0, 1))

    def test_outfit_counts_for_more(self):
        self.assertEqual(wardrobe.stress("red hair, blue coat, boots, smile", "blue coat, boots"), "red hair, (blue coat, boots:1.15), smile")
        self.assertEqual(wardrobe.stress("red hair, green coat", "blue coat"), "red hair, green coat")

    def test_who_wears_what(self):
        who, a, b = ["Ada", "Bea", "Ada", "Bea", "Cleo"], {"id": "a"}, {"id": "b"}
        self.assertEqual(wardrobe.share(who, [a, b], True), [(0, a), (1, b), (2, a), (3, b), (4, a)])
        self.assertEqual(wardrobe.share(who[:2], [None, b], False), [(0, None), (0, b), (1, None), (1, b)])
        self.assertEqual(wardrobe.share(who[:2], [], False), [(0, None), (1, None)])

    def test_keep_change_remove(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            Image.new("RGB", (60, 80), "red").save(p)
            a, b = (wardrobe.keep({"title": "Kimono", "prompt": "red kimono"}, p) for _ in range(2))
        self.assertEqual([x["name"] for x in wardrobe.rows()], ["Kimono 2", "Kimono"])
        self.assertEqual(wardrobe.change(a["id"], "Silk", "blue kimono")["words"], "blue kimono")
        for x in (a, b):
            wardrobe.remove(x["id"])
        self.assertEqual(wardrobe.rows(), [])
        with self.assertRaises(store.Problem):
            wardrobe.find(a["id"])

    def test_reference(self):
        out = io.BytesIO()
        Image.new("RGB", (50, 70), "blue").save(out, "PNG")
        i = wardrobe.take({"image": base64.b64encode(out.getvalue()).decode()})["id"]
        self.assertEqual(wardrobe.check({"id": i, "use": "style", "strength": "x", "words": "red hat"}), {"id": i, "use": "style", "strength": "normal", "words": ""})
        self.assertIsNone(wardrobe.check({}))
        for bad in ({"image": "bm90IGEgcGljdHVyZQ=="}, {"image": ""}):
            with self.assertRaises(store.Problem):
                wardrobe.take(bad)
        with self.assertRaises(store.Problem):
            wardrobe.check({"id": "gone"})


class Rules(unittest.TestCase):
    def test_note_about_pg_outfits(self):
        """Create says that PG clothes are used only when the theme has none for the rating."""
        for more, lent in (({"tops": {"zz velvet top": 2}}, False), ({"tops": {}}, True)):
            with mock.patch.object(rules, "late", lambda theme, man=False: more), mock.patch.object(mix, "own_outfits", lambda *a: {}):
                self.assertEqual(mix.mix("", "fantasy", "nsfw+", "auto", "adult woman, red hair")["lent"], lent)
                self.assertTrue(mix.mix("", "fantasy", "nsfw", "auto", "adult woman, red hair")["lent"])

    def test_clothes_of_r_and_18_stay_there(self):
        """They are in the theme, a picture of PG or PG13 does not use them, and one that was taken out stays out."""
        for theme in store.themes():  # with the lists of PG13 that come with the app
            only = rules._too_much(theme, "sfw")
            self.assertTrue(rules.dressed_for(theme, "nsfw"), theme)
            self.assertFalse(rules._too_much(theme, "nsfw"), theme)
            for i in range(4):
                self.assertFalse(only & {rules.same(x) for x in rules.Draw(theme, "sfw", i, False).make()["clothes"]}, theme)
        more = {g: {} for g in rules.WORN} | {"tops": {"zz velvet top": rules.ALWAYS}}
        with mock.patch.object(rules, "late", lambda theme, man=False: more if theme == "fantasy" and not man else {}):
            self.assertIn("zz velvet top", rules.rules("theme", "fantasy")["tops"]["terms"])
            for g in ("sfw", "nsfw"):
                self.assertNotIn("zz velvet top", rules.for_rating("fantasy", g)["tops"]["terms"])
            self.assertIn("zz velvet top", rules.for_rating("fantasy", "nsfw+")["tops"]["terms"])
            got = copy.deepcopy(rules.rules("theme", "fantasy"))
            del got["tops"]["terms"]["zz velvet top"]
            rules.save("theme", "fantasy", False, got)
            self.assertIn("zz velvet top", rules.rules("theme", "fantasy")["tops"]["terms"])  # R was not here yet when this was saved
            with mock.patch.object(store, "ratings", lambda: ["sfw", "nsfw", "nsfw+"]):
                rules.save("theme", "fantasy", False, got)
            self.assertNotIn("zz velvet top", rules.rules("theme", "fantasy")["tops"]["terms"])
            rules.reset("theme", "fantasy", False)

    def test_defaults_that_come_with_the_app(self):
        """The files in app/defaults can be read, are for adults, and are what a rating or theme starts with."""
        for f in os.listdir(rules.READY):
            kind, _, name = f[:-4].partition(" ")
            got = rules._file(os.path.join(rules.READY, f), 0)
            self.assertLessEqual(set(got), {k for k, _, _ in rules.GROUPS[kind]})
            self.assertFalse([x for g in got.values() for x in g["terms"] if store.YOUNG.search(x)])
            if name in (store.themes() if kind == "theme" else store.ratings()):
                now = rules.rules(kind, name)
                self.assertTrue(all(now[k]["terms"].get(x) == v for k, g in got.items() if k not in ("world", "roles", "props") for x, v in g["terms"].items()), f)

    def test_the_theme_decides_the_clothes(self):
        """A rating has no group for how much is worn, and an older file that still has one is read without it."""
        import rules
        self.assertNotIn("dress", rules.rules("rating", "sfw"))
        self.assertNotIn("dress", rules.clean("rating", {"dress": {"terms": {"nothing": 4}}}))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rules, "_path", lambda kind, name, man=False: os.path.join(d, f"{kind} {name}.txt")):
            with open(os.path.join(d, "rating sfw.txt"), "w", encoding="utf8") as x:
                x.write("--- DRESS ---\nAlways: nothing\n--- FACES ---\nAlways: smile\n")
            self.assertEqual(rules.rules("rating", "sfw")["faces"]["terms"], {"smile": rules.ALWAYS})
            for n in range(12):
                self.assertTrue(rules.Draw("medieval", "sfw", n, False).make()["clothes"])

    """The words of themes and ratings, and how often they are used."""

    def setUp(self):
        self.was, self.at = store.settings()["prompts"], tempfile.mkdtemp(dir=TMP.name)
        shutil.copytree(self.was, os.path.join(self.at, "p"))
        store.save_settings(prompts=os.path.join(self.at, "p"))
        mix._looked = -9.0

    def tearDown(self):
        store.save_settings(prompts=self.was)
        mix._looked = -9.0

    def words(self, n=60, theme="fantasy", rating="sfw", man=False):
        return [[rules.same(x) for x in mix.tags(rules.make(theme, rating, i, man)[1])] for i in range(n)]

    def change(self, kind, name, man=False, **groups):
        got = copy.deepcopy(rules.rules(kind, name, man))
        for k, what in groups.items():
            what(got[k])
        rules.save(kind, name, man, got)

    def test_every_theme_gives_an_outfit(self):
        for t in store.themes():
            for man in (False, True):
                rows = self.words(6, t, man=man)
                self.assertTrue(all(len(x) > 1 for x in rows), (t, man, rows))
                self.assertNotRegex(" ".join(map(", ".join, rows)), store.YOUNG)

    def test_new_character_with_the_name_of_a_ready_made_one(self):
        name = next(n for n, p in mix.data().people.items() if p["man"])
        n = len(mix.data().people)
        mix.drop(name)
        self.assertEqual(len(mix.data().people), n - 1)
        self.assertTrue(mix.learn(name, "gothic", "sfw", "adult woman, silver hair, green eyes, black dress, standing"))
        p = mix.data().people[name]
        self.assertEqual((p["theme"], p["job"], p["man"], "silver hair" in p["look"]), ("gothic", "", False, True))

    def test_same_seed_same_outfit(self):
        self.assertEqual(rules.make("fantasy", "sfw", 5), rules.make("fantasy", "sfw", 5))
        self.assertGreater(len({rules.make("fantasy", "sfw", i)[1] for i in range(30)}), 25)

    def test_frequencies(self):
        levels = {"silver crown": 4, "moon brooch": 3, "star brooch": 1, "sun brooch": 0}
        self.change("theme", "fantasy", extras=lambda g: g.update(terms=dict(levels), rare=.03, force={"moon brooch": 1.3}))
        rows = self.words(200)
        n = {x: sum(x in r for r in rows) for x in levels}
        self.assertEqual((n["silver crown"], n["sun brooch"]), (200, 0))
        self.assertGreater(n["moon brooch"], 4 * n["star brooch"])
        self.assertGreater(n["star brooch"], 0)
        self.assertTrue(70 < n["moon brooch"] < 115, n)  # regularly: in about half of the pictures
        self.assertIn("(moon brooch:1.3)", ", ".join(rules.make("fantasy", "sfw", i)[1] for i in range(20)))
        self.assertEqual(rules.shares("fantasy", "sfw", False)["silver crown"], 100)

    def test_group_that_is_never_used(self):
        self.change("theme", "fantasy", shoes=lambda g: g.update(on=False))
        shoes = set(rules.rules("theme", "fantasy")["shoes"]["terms"])
        self.assertFalse([r for r in self.words() if shoes & set(r)])

    def test_a_few_rare_words_are_rare(self):
        self.change("theme", "fantasy", outfits=lambda g: g.update(terms={"star gown": 1, "moon gown": 1}, rare=.03, force={}), props=lambda g: g.update(terms={"tiny lantern": 2}, force={}))
        rows = self.words(300)
        self.assertLess(sum(bool({"star gown", "moon gown"} & set(r)) for r in rows), 45)
        self.assertTrue(15 < sum("tiny lantern" in r for r in rows) < 65)

    def test_rules_of_an_older_version(self):
        def write(kind, name, text):
            p = rules._path(kind, name, False)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf8") as f:
                f.write(text)
        write("theme", "fantasy", "--- SHOES ---\nhow often: always\nhow many: 1 to 1\nregularly: boots\nrarely: sandals\nnever: heels\n\n--- OUTFITS ---\nhow often: rarely\nhow many: 1 to 1\nnormal: gown, (robe:1.2)\n\n--- PROPS ---\nhow often: never\nhow many: 1 to 2\nnormal: moss\n")
        got = rules.rules("theme", "fantasy")
        self.assertEqual((got["shoes"]["on"], got["props"]["on"], got["shoes"]["terms"]["heels"]), (True, False, 0))
        self.assertGreater(got["shoes"]["terms"]["boots"], got["shoes"]["terms"]["sandals"])
        self.assertEqual(got["outfits"]["force"], {"robe": 1.2})
        d = rules.Draw("fantasy", "sfw", 1, False)
        self.assertGreater(d.likely(got["shoes"]), .8)
        self.assertLess(d.likely(d.theme["outfits"]), .3)  # as a PG picture has it
        rules.save("theme", "fantasy", False, copy.deepcopy(got))
        self.assertEqual(rules.rules("theme", "fantasy"), got)

    def test_rating_goes_before_theme(self):
        self.change("rating", "sfw", poses=lambda g: g.update(terms={"standing": 4}))
        for r in self.words():
            self.assertIn("standing", r)

    def test_never_counts_for_outfits_from_the_lists_too(self):
        name = next(n for n, x in mix.own_outfits("fantasy", "sfw").items() if "boots" in mix.tags(x))
        self.assertIn("boots", mix.mix(name, "fantasy", "sfw", name)["prompt"])
        self.change("theme", "fantasy", shoes=lambda g: g["terms"].update(boots=0))
        self.assertNotIn("boots", mix.tags(mix.mix(name, "fantasy", "sfw", name)["prompt"]))

    def test_saved_rules_read_back_the_same(self):
        for kind, name in (("theme", "fantasy"), ("rating", "sfw")):
            was = copy.deepcopy(rules.rules(kind, name))
            rules.save(kind, name, False, was)
            self.assertTrue(rules.edited(kind, name))
            self.assertEqual(rules.rules(kind, name), was)
            rules.reset(kind, name, False)
            self.assertEqual((rules.edited(kind, name), rules.rules(kind, name)), (False, was))

    def test_always_words_of_the_world_are_the_theme_prompt(self):
        self.change("theme", "fantasy", world=lambda g: g["terms"].update({"glowing mist": 4, "(high fantasy:1.3)": 4}))
        self.assertIn("glowing mist", store.themes()["fantasy"])
        self.assertIn("(high fantasy:1.3)", store.themes()["fantasy"])

    def test_adults_only(self):
        for bad in ("schoolgirl teen", "child"):
            with self.assertRaises(store.Problem):
                self.change("theme", "fantasy", roles=lambda g: g["terms"].update({bad: 2}))
        with self.assertRaises(store.Problem):
            rules.new("rating", "teen", "sfw")
        with self.assertRaises(store.Problem):
            rules.save_shared("sfw", "{prompt}, child")

    def test_new_theme_and_rating(self):
        self.assertEqual(rules.new("theme", "Cherry Blossom", "fantasy"), "cherry_blossom")
        self.assertEqual(rules.new("rating", "cosy", "sfw"), "cosy")
        self.assertIn("cosy", store.ratings())
        self.assertNotIn("rules", store.ratings())
        self.assertGreater(len(rules.make("cherry_blossom", "cosy", 1)[1]), 20)
        p = mix.mix("", "cherry_blossom", "cosy", "auto", "red hair, green eyes")
        self.assertTrue(p["prompt"] and p["common"] and p["negative"])
        with self.assertRaises(store.Problem):
            rules.new("rating", "cosy", "sfw")
        for kind, name in (("theme", "fantasy"), ("rating", "sfw")):
            with self.assertRaises(store.Problem):
                rules.remove(kind, name)
        rules.remove("rating", "cosy")
        rules.remove("theme", "cherry_blossom")
        self.assertNotIn("cosy", store.ratings())
        self.assertNotIn("cherry_blossom", store.themes())

    def test_one_negative_prompt(self):
        self.assertEqual({mix.shared(t, r)[1] for t in ("fantasy", "gothic") for r in store.ratings()}, {store.NEGATIVE})
        self.assertEqual(store.negative("add", "hat, glasses"), store.NEGATIVE + ", hat, glasses")
        self.assertEqual(store.negative("replace", "hat"), "hat")
        with self.assertRaises(store.Problem):
            store.negative("replace", " ")
        store.save_negative("blurry, text")
        try:
            self.assertEqual((store.negative(), mix.mix("", "fantasy", "sfw", "auto", "red hair")["negative"]), ("blurry, text",) * 2)
            self.assertIn("childlike", store.final_prompt("red hair", "", store.negative("replace", "hat"))[1])  # adults, whatever was written
        finally:
            store.save_negative("")
        self.assertEqual(store.negative(), store.NEGATIVE)
        sent = store.whole(*store.final_prompt("red hair", "", store.negative()))[1].split(", ")
        self.assertEqual([x for x in store.NEGATIVE.split(", ") if x not in sent], [])  # every word reaches the engine

    def test_two_tags_for_the_pose_at_most(self):
        for theme, man in (("fantasy", False), ("pirate", True)):
            for rating in store.ratings():
                sure = {x for kind, n in (("theme", theme), ("rating", rating)) for k in rules.STANCE for x, v in rules.rules(kind, n, man)[k]["terms"].items() if v == 4}
                for i in range(40):
                    got = rules.Draw(theme, rating, i, man).make()
                    self.assertLessEqual(len([x for k in rules.STANCE for x in got[k] if x not in sure]), 2)
                for i in range(15):
                    for many in (None, 1, 2, 6):
                        self.assertLessEqual(len(pick.draw("pose", theme, rating, man, seed=i, many=many)), min(2, many or 2))
        # what is always there stays, also when it is more than two
        self.change("rating", "sfw", **{k: lambda g: g.update(terms={}) for k in ("poses", "views", "faces")})
        self.change("theme", "fantasy", poses=lambda g: g.update(terms={"standing": 4}), views=lambda g: g.update(terms={"from side": 4}), faces=lambda g: g.update(terms={"smile": 4, "grin": 3}))
        for words in self.words(20):
            self.assertTrue({"standing", "from side", "smile"} <= set(words))
            self.assertNotIn("grin", words)

    def test_what_is_shown_comes_first(self):
        keys = [g["key"] for g in rules.look("rating", "sfw", False)["groups"]]
        self.assertEqual(keys[0], "details")
        self.assertNotIn("clothes", keys)

    def test_names_of_ratings(self):
        self.assertEqual([store.shown(x) for x in (*store.RATINGS, "cosy")], ["PG", "PG13", "R", "18+", "cosy"])
        self.assertEqual([store.inner(x) for x in ("pg", "PG-13", "R", "18+", "sfw", "cosy")], ["sfw", "nsfw", "nsfw+", "nsfw++", "sfw", "cosy"])
        with self.assertRaises(store.Problem):
            rules.new("rating", "PG", "sfw")
        self.assertEqual(rules.new("rating", "R", "sfw"), "nsfw+")
        self.assertIn("nsfw+", store.ratings())


if __name__ == "__main__":
    unittest.main()
