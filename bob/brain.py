"""Randomly initialized personality. Only explicit feedback changes it."""
from __future__ import annotations
from dataclasses import dataclass, field
import random

def clamp(value, low, high):
    return max(low, min(high, value))

@dataclass
class BobBrain:
    curiosity: float = field(default_factory=lambda: random.uniform(0.15, 0.95))
    speed: float = field(default_factory=lambda: random.uniform(0.12, 0.28))
    boldness: float = field(default_factory=lambda: random.uniform(0.15, 0.85))
    score: int = 0
    feedback_count: int = 0

    def feedback(self, positive: bool) -> None:
        direction = 1 if positive else -1
        self.curiosity = clamp(self.curiosity + direction * 0.025, 0.02, 1.0)
        self.speed = clamp(self.speed + direction * 0.003, 0.06, 0.35)
        self.boldness = clamp(self.boldness + direction * 0.02, 0.0, 1.0)
        self.score += direction
        self.feedback_count += 1

    def to_dict(self):
        return {"version": 2, "curiosity": self.curiosity, "speed": self.speed,
                "boldness": self.boldness, "score": self.score,
                "feedback_count": self.feedback_count}

    @classmethod
    def from_dict(cls, data):
        if data.get("version") != 2:
            raise ValueError("Unsupported brain version")
        return cls(curiosity=clamp(float(data["curiosity"]), 0.02, 1.0),
                   speed=clamp(float(data["speed"]), 0.06, 0.35),
                   boldness=clamp(float(data["boldness"]), 0.0, 1.0),
                   score=int(data.get("score", 0)),
                   feedback_count=int(data.get("feedback_count", 0)))
