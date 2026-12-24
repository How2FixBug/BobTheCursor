#!/usr/bin/env python3
"""Local HTTP server for Bob. The simulation and brain run in Python."""
from __future__ import annotations

import json
import mimetypes
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from bob.brain import BobBrain
from bob.config import BRAIN_SAVE_PATH, HOST, PORT, TICK_SECONDS
from bob.simulation import BobSimulation

ROOT = Path(__file__).resolve().parent
SAVE_PATH = ROOT / BRAIN_SAVE_PATH
lock = threading.RLock()


def load_brain() -> BobBrain:
    if SAVE_PATH.is_file():
        try:
            return BobBrain.from_dict(json.loads(SAVE_PATH.read_text(encoding="utf-8")))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            print("[Bob] Existing brain save was invalid; starting randomly.")
    return BobBrain()


simulation = BobSimulation(load_brain())


def save_brain() -> None:
    SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAVE_PATH.write_text(json.dumps(simulation.brain.to_dict(), indent=2), encoding="utf-8")


def run_simulation() -> None:
    while True:
        with lock:
            simulation.step()
        time.sleep(TICK_SECONDS)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[Bob] " + (fmt % args))

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 100_000:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            with lock:
                return self.send_json(simulation.snapshot())
        relative = "index.html" if path == "/" else path.lstrip("/")
        file_path = (ROOT / relative).resolve()
        if ROOT not in file_path.parents or not file_path.is_file():
            return self.send_error(404)
        content = file_path.read_bytes()
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        global simulation
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            with lock:
                if path == "/api/player":
                    simulation.observe_player(data["x"], data["y"])
                    return self.send_json({"ok": True})
                if path == "/api/feedback":
                    action = data.get("action")
                    if action not in ("congratulate", "scold"):
                        return self.send_json({"ok": False, "error": "Unknown feedback"}, 400)
                    simulation.brain.feedback(action == "congratulate")
                    save_brain()
                    return self.send_json({"ok": True, "feedback_count": simulation.brain.feedback_count})
                if path == "/api/reset":
                    # A reset means a completely fresh random Bob, including a new brain and position.
                    simulation = BobSimulation(BobBrain())
                    save_brain()
                    return self.send_json({"ok": True, "reset": True})
            return self.send_error(404)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            return self.send_json({"ok": False, "error": str(exc)}, 400)


if __name__ == "__main__":
    threading.Thread(target=run_simulation, daemon=True, name="bob-simulation").start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Bob is running at http://{HOST}:{PORT}")
    print("Press Ctrl+C in this Terminal window to stop Bob.")
    threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Bob] Stopped.")
    finally:
        server.server_close()
