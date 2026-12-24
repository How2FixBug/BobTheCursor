"""Randomly initialized controller. It only learns from explicit feedback."""
from __future__ import annotations

from dataclasses import dataclass, field
import random


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class BobBrain:
    # Each new Bob gets a random starting brain, but it never drifts on its own.
    follow_gain: float = field(default_factory=lambda: random.uniform(1.0, 2.3))
    max_speed: float = field(default_factory=lambda: random.uniform(0.18, 0.38))
    confidence: float = field(default_factory=lambda: random.uniform(0.35, 0.65))
    score: int = 0
    feedback_count: int = 0

    def feedback(self, positive: bool) -> None:
        """Apply one small learning update for one deliberate button press."""
        direction = 1 if positive else -1
        self.follow_gain = clamp(self.follow_gain + direction * 0.025, 0.65, 2.8)
        self.max_speed = clamp(self.max_speed + direction * 0.004, 0.12, 0.42)
        self.confidence = clamp(self.confidence + direction * 0.01, 0.05, 0.95)
        self.score += direction
        self.feedback_count += 1

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "follow_gain": self.follow_gain,
            "max_speed": self.max_speed,
            "confidence": self.confidence,
            "score": self.score,
            "feedback_count": self.feedback_count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BobBrain":
        if data.get("version") != 1:
            raise ValueError("Unsupported Bob brain version")
        return cls(
            follow_gain=clamp(float(data["follow_gain"]), 0.65, 2.8),
            max_speed=clamp(float(data["max_speed"]), 0.12, 0.42),
            confidence=clamp(float(data["confidence"]), 0.05, 0.95),
            score=int(data.get("score", 0)),
            feedback_count=int(data.get("feedback_count", 0)),
        )
