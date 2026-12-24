"""Bob's world, delayed vision, and movement."""
from __future__ import annotations

import math
import random
import time
from collections import deque

from .brain import BobBrain, clamp
from .config import PLAYER_DELAY_SECONDS


class BobSimulation:
    def __init__(self, brain: BobBrain | None = None):
        self.brain = brain or BobBrain()
        self.x = random.uniform(0.08, 0.92)
        self.y = random.uniform(0.08, 0.92)
        self.history = deque()
        self.target = None
        self.last_tick = time.monotonic()

    def observe_player(self, x: float, y: float) -> None:
        now = time.monotonic()
        self.history.append((now, clamp(float(x), 0, 1), clamp(float(y), 0, 1)))
        cutoff = now - 5
        while len(self.history) > 2 and self.history[1][0] < cutoff:
            self.history.popleft()

    def delayed_target(self, now: float):
        wanted = now - PLAYER_DELAY_SECONDS
        if not self.history or wanted < self.history[0][0]:
            return None
        previous = self.history[0]
        for current in list(self.history)[1:]:
            if current[0] >= wanted:
                span = current[0] - previous[0]
                amount = 0 if span <= 0 else clamp((wanted - previous[0]) / span, 0, 1)
                return (previous[1] + (current[1] - previous[1]) * amount,
                        previous[2] + (current[2] - previous[2]) * amount)
            previous = current
        return (previous[1], previous[2])

    def step(self) -> None:
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0, 0.05)
        self.last_tick = now
        self.target = self.delayed_target(now)
        if self.target is None:
            return
        dx, dy = self.target[0] - self.x, self.target[1] - self.y
        distance = math.hypot(dx, dy)
        if distance < 1e-6:
            return
        speed = min(self.brain.max_speed, distance * self.brain.follow_gain)
        amount = min(distance, speed * dt)
        self.x = clamp(self.x + dx / distance * amount, 0.005, 0.995)
        self.y = clamp(self.y + dy / distance * amount, 0.005, 0.995)

    def snapshot(self) -> dict:
        return {
            "x": self.x,
            "y": self.y,
            "target": ({"x": self.target[0], "y": self.target[1]} if self.target else None),
            "delay_ms": int(PLAYER_DELAY_SECONDS * 1000),
        }
