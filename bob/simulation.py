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
        self.action_ticks_remaining = 0
        self.current_direction = (0.0, 0.0)
        self.step_count = 0

    def observe_player(self, x, y):
        self.player = (clamp(float(x), 0, 1), clamp(float(y), 0, 1))

    def _features(self):
        if self.player is None:
            return [1.0, 0.0, 0.0, 0.0, self.brain.curiosity, self.brain.boldness,\n                    self.current_direction[0], self.current_direction[1],\n                    self.x, 1.0 - self.x, self.y, 1.0 - self.y]
        dx, dy = self.player[0] - self.x, self.player[1] - self.y
        distance = math.hypot(dx, dy)
        nx, ny = (dx / distance, dy / distance) if distance > 1e-8 else (0.0, 0.0)
        return [1.0, nx, ny, clamp(distance, 0.0, 1.0),
                self.brain.curiosity, self.brain.boldness,
                self.current_direction[0], self.current_direction[1]]

    def step(self, dt_override=None):
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0, 0.05) if dt_override is None else clamp(float(dt_override), 0, 0.05)
        self.last_tick = now
        if dt <= 0:
            return
        self.step_count += 1
        # Hold each chosen action briefly. Choosing a fresh random direction
        # every 1/60 second makes Bob jitter instead of moving deliberately.
        if self.action_ticks_remaining <= 0:
            features = self._features()
            action, probabilities = self.brain.choose_action(features)
            self.last_action = action
            self.experiences.append((features, action, probabilities, self.step_count, now))
            self.current_direction = DIRECTIONS[action]
            self.action_ticks_remaining = 12  # 0.2 simulated seconds at 60 Hz

        dx, dy = self.current_direction
        margin = 0.015
        amount = self.brain.speed * dt
        next_x = self.x + dx * amount
        next_y = self.y + dy * amount

        # Bounce the current movement vector before crossing a boundary.
        if next_x < margin or next_x > 1.0 - margin:
            dx = -dx
        if next_y < margin or next_y > 1.0 - margin:
            dy = -dy
        self.current_direction = (dx, dy)
        self.x = clamp(self.x + dx * amount, margin, 1.0 - margin)
        self.y = clamp(self.y + dy * amount, margin, 1.0 - margin)
        self.action_ticks_remaining -= 1

    def feedback(self, positive):
        now = time.monotonic()
        recent = []
        # Learn from the last few seconds, weighting the most recent choices more.
        for features, action, probabilities, _step, timestamp in self.experiences:
            age = now - timestamp
            if age <= 3.0:
                recent.append((features, action, probabilities, max(0.15, 1.0 - age / 3.0)))
        self.brain.learn(recent, positive)
        self.experiences.clear()

    def apply_reward_batch(self, rewards, start_step):
        """Assign shaped rewards to the policy decisions that preceded them."""
        if not isinstance(rewards, list) or not rewards:
            self.experiences.clear()
            return
        clean = [clamp(float(value), -1.0, 1.0) for value in rewards]
        prepared, returns = [], []
        for features, action, probabilities, decision_step, _timestamp in self.experiences:
            offset = max(0, decision_step - int(start_step))
            # Discount later feedback so decisions closest to the outcome receive
            # the strongest credit, while earlier choices still receive some.
            value = sum(reward * (0.97 ** (index - offset))
                        for index, reward in enumerate(clean) if index >= offset)
            prepared.append((features, action, probabilities))
            returns.append(value)
        self.brain.learn_rewards(prepared, returns)
        self.experiences.clear()

    def snapshot(self):
        return {"x": self.x, "y": self.y,
                "feedback_count": self.brain.feedback_count,
                "score": self.brain.score}
