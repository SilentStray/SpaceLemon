"""Checks that need no graphics card, no model files and no engine. Run: python -m unittest discover tests -v"""
import asyncio
import hashlib
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["STUDIO_DATA"] = os.path.join(TMP.name, "data")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HOME, "app"))

import detail  # noqa: E402
import face  # noqa: E402
import main  # noqa: E402
import mix  # noqa: E402
import parts  # noqa: E402
import store  # noqa: E402
import wall  # noqa: E402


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

    def test_prompts_cover_every_rating(self):
        for r in store.RATINGS:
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
        asyncio.run(go())


if __name__ == "__main__":
    unittest.main()
