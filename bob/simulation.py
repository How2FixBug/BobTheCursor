"""Bob's independent cursor simulation and perception of the player's cursor."""
from __future__ import annotations
import math, random, time
from .brain import BobBrain, clamp

class BobSimulation:
    def __init__(self, brain: BobBrain | None = None):
        self.brain = brain or BobBrain()
        self.x, self.y = random.uniform(0.08, 0.92), random.uniform(0.08, 0.92)
        self.player = None
        self.wander_target = self._new_target()
        self.last_tick = time.monotonic()
        self.target_timer = random.uniform(1.0, 3.0)

    def _new_target(self):
        return (random.uniform(0.05, 0.95), random.uniform(0.05, 0.95))

    def observe_player(self, x, y):
        self.player = (clamp(float(x), 0, 1), clamp(float(y), 0, 1))

    def step(self):
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0, 0.05)
        self.last_tick = now
        self.target_timer -= dt
        if self.target_timer <= 0 or math.hypot(self.wander_target[0]-self.x, self.wander_target[1]-self.y) < 0.025:
            self.wander_target = self._new_target()
            self.target_timer = random.uniform(1.0, 3.0)
        tx, ty = self.wander_target
        if self.player:
            dx, dy = self.player[0]-self.x, self.player[1]-self.y
            distance = math.hypot(dx, dy)
            if distance < 0.22:
                interaction = (0.22-distance)/0.22
                approach = (self.brain.curiosity-0.5)*2.0*self.brain.boldness
                strength = interaction*approach*0.75
                tx = clamp(tx+dx*strength, 0.02, 0.98)
                ty = clamp(ty+dy*strength, 0.02, 0.98)
        dx, dy = tx-self.x, ty-self.y
        distance = math.hypot(dx, dy)
        if distance > 1e-6:
            amount = min(distance, self.brain.speed*dt)
            self.x = clamp(self.x+dx/distance*amount, 0.005, 0.995)
            self.y = clamp(self.y+dy/distance*amount, 0.005, 0.995)

    def snapshot(self):
        return {"x": self.x, "y": self.y}
