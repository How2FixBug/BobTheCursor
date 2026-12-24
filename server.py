#!/usr/bin/env python3
"""Bob's local simulation server. Standard library only; binds to localhost."""
from __future__ import annotations

import json
import math
import random
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SAVE_PATH = DATA_DIR / "bob_brain.json"
HOST, PORT = "127.0.0.1", 8765
DELAY_SECONDS = 1.0
TICK_SECONDS = 1 / 60
lock = threading.RLock()


def clamp(value, low, high):
    return max(low, min(high, value))


class Bob:
    def __init__(self):
        self.x = random.uniform(0.08, 0.92)
        self.y = random.uniform(0.08, 0.92)
        self.follow_gain = random.uniform(1.25, 2.15)
        self.max_speed = random.uniform(0.18, 0.32)  # normalized world widths per second
        self.confidence = random.uniform(0.42, 0.58)
        self.learned = False
        self.score = 0.0
        self.experience_count = 0
        self.history = []
        self.last_target = None
        self.last_plan = "Waiting for the player"
        self.last_feedback = "No feedback yet"
        self.started_at = time.time()
        self.last_tick = time.monotonic()

    def observe_player(self, x, y):
        now = time.monotonic()
        self.history.append((now, clamp(x, 0, 1), clamp(y, 0, 1)))
        cutoff = now - 8
        while len(self.history) > 2 and self.history[1][0] < cutoff:
            self.history.pop(0)

    def delayed_target(self, now):
        wanted = now - DELAY_SECONDS
        if not self.history or wanted < self.history[0][0]:
            return None
        i = len(self.history) - 1
        while i > 0 and self.history[i][0] > wanted:
            i -= 1
        a = self.history[i]
        b = self.history[min(i + 1, len(self.history) - 1)]
        if a[0] == b[0]:
            return (a[1], a[2])
        f = clamp((wanted - a[0]) / (b[0] - a[0]), 0, 1)
        return (a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)

    def step(self):
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0, 0.05)
        self.last_tick = now
        target = self.delayed_target(now)
        self.last_target = target
        if target is None:
            self.last_plan = "Waiting for 1 second of vision"
            return
        dx, dy = target[0] - self.x, target[1] - self.y
        distance = math.hypot(dx, dy)
        self.last_plan = "Follow delayed player" if distance > 0.025 else "Stay with player"
        speed = min(self.max_speed, distance * self.follow_gain)
        step = min(distance, speed * dt)
        if distance > 1e-9:
            self.x = clamp(self.x + dx / distance * step, 0.015, 0.985)
            self.y = clamp(self.y + dy / distance * step, 0.015, 0.985)

    def feedback(self, positive):
        self.score += 1 if positive else -1
        self.experience_count += 1
        self.learned = True
        self.follow_gain = clamp(self.follow_gain + (0.045 if positive else -0.035), 0.55, 3.2)
        self.max_speed = clamp(self.max_speed + (0.012 if positive else -0.009), 0.08, 0.48)
        self.confidence = clamp(self.confidence + (0.035 if positive else -0.03), 0.05, 0.95)
        self.last_feedback = "Congratulated" if positive else "Scolded"

    def snapshot(self):
        return {
            "format": "bob-local-brain",
            "version": 1,
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "brain": {
                "follow_gain": self.follow_gain,
                "max_speed": self.max_speed,
                "confidence": self.confidence,
                "learned": self.learned,
            },
            "score": self.score,
            "experience_count": self.experience_count,
            "position": {"x": self.x, "y": self.y},
        }

    def load_snapshot(self, data):
        if data.get("format") != "bob-local-brain" or data.get("version") != 1:
            raise ValueError("Not a compatible Bob local brain save.")
        brain = data["brain"]
        self.follow_gain = clamp(float(brain["follow_gain"]), 0.55, 3.2)
        self.max_speed = clamp(float(brain["max_speed"]), 0.08, 0.48)
        self.confidence = clamp(float(brain["confidence"]), 0.05, 0.95)
        self.learned = bool(brain.get("learned", False))
        self.score = float(data.get("score", 0))
        self.experience_count = int(data.get("experience_count", 0))
        pos = data.get("position", {})
        self.x = clamp(float(pos.get("x", self.x)), 0.015, 0.985)
        self.y = clamp(float(pos.get("y", self.y)), 0.015, 0.985)


bob = Bob()


def simulation_loop():
    while True:
        with lock:
            bob.step()
        time.sleep(TICK_SECONDS)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[Bob] " + (fmt % args))

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 100_000:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/export":
            with lock:
                return self.send_json(bob.snapshot())
        if path == "/api/state":
            with lock:
                target = bob.last_target
                payload = {
                    "running": True,
                    "x": bob.x, "y": bob.y,
                    "target": {"x": target[0], "y": target[1]} if target else None,
                    "plan": bob.last_plan,
                    "brain_state": "Learning from feedback" if bob.learned else "Random initialization",
                    "distance": math.hypot(target[0] - bob.x, target[1] - bob.y) if target else None,
                    "score": bob.score,
                    "confidence": bob.confidence,
                    "experience_count": bob.experience_count,
                    "last_feedback": bob.last_feedback,
                    "delay_ms": int(DELAY_SECONDS * 1000),
                }
            return self.send_json(payload)
        if path == "/" or path == "/index.html":
            file_path = ROOT / "index.html"
        else:
            file_path = (ROOT / path.lstrip("/")).resolve()
            if ROOT not in file_path.parents:
                return self.send_error(403)
        if not file_path.is_file():
            return self.send_error(404)
        content = file_path.read_bytes()
        content_type = "text/html; charset=utf-8" if file_path.suffix == ".html" else "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            with lock:
                if path == "/api/player":
                    bob.observe_player(float(data["x"]), float(data["y"]))
                    return self.send_json({"ok": True})
                if path == "/api/feedback":
                    bob.feedback(bool(data.get("positive")))
                    return self.send_json({"ok": True, "last_feedback": bob.last_feedback})
                if path == "/api/save":
                    DATA_DIR.mkdir(exist_ok=True)
                    SAVE_PATH.write_text(json.dumps(bob.snapshot(), indent=2), encoding="utf-8")
                    return self.send_json({"ok": True, "path": "data/bob_brain.json"})
                if path == "/api/load":
                    if not SAVE_PATH.is_file():
                        return self.send_json({"ok": False, "error": "No save exists yet."}, 404)
                    bob.load_snapshot(json.loads(SAVE_PATH.read_text(encoding="utf-8")))
                    return self.send_json({"ok": True})
                if path == "/api/import":
                    bob.load_snapshot(data)
                    return self.send_json({"ok": True})
            return self.send_error(404)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            return self.send_json({"ok": False, "error": str(exc)}, 400)


if __name__ == "__main__":
    threading.Thread(target=simulation_loop, daemon=True, name="bob-simulation").start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Bob is running locally: http://{HOST}:{PORT}")
    threading.Timer(1.0, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
    print("Press Ctrl+C to stop. Brain saves go in ./data/bob_brain.json")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBob stopped.")
    finally:
        server.server_close()
