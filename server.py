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
training_active = False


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
            if not training_active:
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
        global simulation, training_active
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            with lock:
                if path == "/api/player":
                    simulation.observe_player(data["x"], data["y"])
                    return self.send_json({"ok": True})
                if path == "/api/train-reward":
                    simulation.apply_reward_batch(data.get("rewards", []), int(data.get("start_step", 0)))
                    training_active = False
                    save_brain()
                    return self.send_json({"ok": True, "feedback_count": simulation.brain.feedback_count})
                if path == "/api/train-batch":
                    training_active = True
                    # Apply the previous batch's reward signal before collecting new decisions.
                    rewards = data.get("rewards", [])
                    if rewards:
                        simulation.apply_reward_batch(rewards, int(data.get("reward_start_step", 0)))
                        save_brain()
                    batch_start_step = simulation.step_count
                    # Fast-forward many 60 Hz simulation frames in one request.
                    steps = max(1, min(240, int(data.get("steps", 120))))
                    mode = data.get("mode", "chase")
                    if mode not in ("chase", "flee", "random", "orbit", "pause"):
                        return self.send_json({"ok": False, "error": "Unknown training mode"}, 400)
                    x = max(0.0, min(1.0, float(data.get("x", 0.5))))
                    y = max(0.0, min(1.0, float(data.get("y", 0.5))))
                    speed = max(0.02, min(1.5, float(data.get("speed", 0.35))))
                    turn_every = max(0.2, min(10.0, float(data.get("turn_every", 1.5))))
                    radius = max(0.05, min(0.8, float(data.get("radius", 0.2))))
                    angle = float(data.get("angle", 0.0))
                    step_count = int(data.get("step_count", 0))
                    samples = []
                    for _ in range(steps):
                        bx, by = simulation.x, simulation.y
                        dx, dy = bx - x, by - y
                        distance = max(0.0001, (dx * dx + dy * dy) ** 0.5)
                        if mode == "chase":
                            x += dx / distance * speed / 60.0
                            y += dy / distance * speed / 60.0
                        elif mode == "flee":
                            # Choose a smooth escape heading by looking ahead,
                            # rather than blindly steering directly away from Bob.
                            # Candidate headings are scored for predicted separation,
                            # room from the walls, and continuity with the last heading.
                            import math
                            best_score = -float("inf")
                            best_vx, best_vy = -dx / distance, -dy / distance
                            previous_vx = math.cos(angle)
                            previous_vy = math.sin(angle)
                            lookahead = 0.55
                            for candidate in range(24):
                                heading = candidate * (2.0 * math.pi / 24.0)
                                vx, vy = math.cos(heading), math.sin(heading)
                                projected_x = x + vx * speed * lookahead
                                projected_y = y + vy * speed * lookahead
                                future_bob_x = bx
                                future_bob_y = by
                                separation = math.hypot(projected_x - future_bob_x,
                                                        projected_y - future_bob_y)
                                wall_clearance = min(projected_x, 1.0 - projected_x,
                                                     projected_y, 1.0 - projected_y)
                                # Penalize headings that would run into a wall,
                                # while retaining a little momentum to prevent zig-zags.
                                momentum = vx * previous_vx + vy * previous_vy
                                score = (separation
                                         + 0.42 * max(0.0, min(0.5, wall_clearance))
                                         + 0.075 * momentum)
                                if score > best_score:
                                    best_score = score
                                    best_vx, best_vy = vx, vy
                            angle = math.atan2(best_vy, best_vx)
                            x += best_vx * speed / 60.0
                            y += best_vy * speed / 60.0
                        elif mode == "random":
                            if step_count % max(1, round(turn_every * 60)) == 0:
                                import random
                                angle += (random.random() - 0.5) * 3.141592653589793 * 2
                            import math
                            next_x = x + math.cos(angle) * speed / 60.0
                            next_y = y + math.sin(angle) * speed / 60.0
                            # Bounce the training cursor off the desktop edges;
                            # clamping alone would leave it parked in a corner.
                            if next_x < 0.015 or next_x > 0.985:
                                angle = math.pi - angle
                            if next_y < 0.015 or next_y > 0.985:
                                angle = -angle
                            x += math.cos(angle) * speed / 60.0
                            y += math.sin(angle) * speed / 60.0
                        elif mode == "orbit":
                            angle += speed / max(0.05, radius) / 60.0
                            x = bx + __import__("math").cos(angle) * radius
                            y = by + __import__("math").sin(angle) * radius
                        x = max(0.015, min(0.985, x))
                        y = max(0.015, min(0.985, y))
                        simulation.observe_player(x, y)
                        simulation.step(1.0 / 60.0)
                        step_count += 1
                        samples.append({"x": simulation.x, "y": simulation.y,
                                        "player_x": x, "player_y": y})
                    return self.send_json({"ok": True, "x": x, "y": y,
                                           "angle": angle, "step_count": step_count,
                                           "batch_start_step": batch_start_step,
                                           "samples": samples,
                                           "state": simulation.snapshot()})
                if path == "/api/feedback":
                    action = data.get("action")
                    if action not in ("congratulate", "scold"):
                        return self.send_json({"ok": False, "error": "Unknown feedback"}, 400)
                    simulation.feedback(action == "congratulate")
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
