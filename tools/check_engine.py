"""Starts the app's own server with the engine in the folder engine, and waits until the engine answers. No graphics card is needed."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = tempfile.mkdtemp()
env = {**os.environ, "STUDIO_CPU": "1", "STUDIO_PORT": "8190", "STUDIO_DATA": data}
p = subprocess.Popen([os.path.join(HOME, "engine", "python", "python.exe"), os.path.join(HOME, "app", "main.py"), "--no-window"], env=env)
want = {"IPAdapterAdvanced", "FaceDetailer", "UltralyticsDetectorProvider", "Florence2Run", "ControlNetLoader"}
ok, end = False, time.time() + 900
try:
    while time.time() < end and p.poll() is None and not ok:
        time.sleep(2)
        try:
            now = json.load(urllib.request.urlopen("http://127.0.0.1:8190/api/state", timeout=5))
            ok = now["ready"]
            if now["engine"] == "Stopped":
                break
        except OSError:
            pass
    if ok:
        nodes = set(json.load(urllib.request.urlopen("http://127.0.0.1:8191/object_info", timeout=120)))
        graph = json.load(open(os.path.join(HOME, "app", "graph.json"), encoding="utf8"))
        need = {n["class_type"] for n in graph.values()} | want
        print(len(nodes), "parts; missing:", sorted(need - nodes))
        ok = not need - nodes
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    if not ok:
        for f in ("engine.log", "app.log"):
            log = os.path.join(data, "logs", f)
            if os.path.isfile(log):
                lines = open(log, encoding="utf8", errors="replace").read().splitlines()[-80:]
                print("\n".join(lines))
                if os.environ.get("GITHUB_ACTIONS"):  # so the reason can be read on the page of the run
                    print(f"::error title={f}::" + "%0A".join(lines)[-3500:].replace("\r", ""))
sys.exit(0 if ok else "The engine did not start as it should.")
