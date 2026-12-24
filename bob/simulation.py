"""Bob's independent cursor and online policy-learning simulation."""
from __future__ import annotations
from collections import deque
import math
import random
import time
from .brain import BobBrain, clamp

DIRECTIONS = [
    (1.0, 0.0), (0.7071, 0.7071), (0.0, 1.0), (-0.7071, 0.7071),
    (-1.0, 0.0), (-0.7071, -0.7071), (0.0, -1.0), (0.7071, -0.7071)
]

class BobSimulation:
    def __init__(self, brain: BobBrain | None = None):
        self.brain = brain or BobBrain()
        self.x, self.y = random.uniform(0.08, 0.92), random.uniform(0.08, 0.92)
        self.player = None
        self.last_tick = time.monotonic()
        self.experiences = deque(maxlen=240)
        self.last_action = None

    def observe_player(self, x, y):
        self.player = (clamp(float(x), 0, 1), clamp(float(y), 0, 1))

    def _features(self):
        if self.player is None:
            return [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        dx, dy = self.player[0] - self.x, self.player[1] - self.y
        distance = math.hypot(dx, dy)
        nx, ny = (dx / distance, dy / distance) if distance > 1e-8 else (0.0, 0.0)
        return [1.0, nx, ny, clamp(distance, 0.0, 1.0),
                self.brain.curiosity, self.brain.boldness]

    def step(self, dt_override=None):
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0, 0.05) if dt_override is None else clamp(float(dt_override), 0, 0.05)
        self.last_tick = now
        if dt <= 0:
            return
        features = self._features()
        action, probabilities = self.brain.choose_action(features)
        self.last_action = action
        self.experiences.append((features, action, probabilities, now))
        dx, dy = DIRECTIONS[action]
        # Reflect movement at the desktop edges instead of letting Bob press
        # against a boundary indefinitely and become stuck in a corner.
        margin = 0.015
        if (self.x <= margin and dx < 0) or (self.x >= 1.0 - margin and dx > 0):
            dx = -dx
        if (self.y <= margin and dy < 0) or (self.y >= 1.0 - margin and dy > 0):
            dy = -dy
        amount = self.brain.speed * dt
        self.x = clamp(self.x + dx * amount, margin, 1.0 - margin)
        self.y = clamp(self.y + dy * amount, margin, 1.0 - margin)

    def feedback(self, positive):
        now = time.monotonic()
        recent = []
        # Learn from the last few seconds, weighting the most recent choices more.
        for features, action, probabilities, timestamp in self.experiences:
            age = now - timestamp
            if age <= 3.0:
                recent.append((features, action, probabilities, max(0.15, 1.0 - age / 3.0)))
        self.brain.learn(recent, positive)
        self.experiences.clear()

    def snapshot(self):
        return {"x": self.x, "y": self.y,
                "feedback_count": self.brain.feedback_count,
                "score": self.brain.score}
