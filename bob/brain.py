"""Bob's randomly initialized action policy and feedback learning."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
import random

ACTIONS = 8
FEATURES = 6

def clamp(value, low, high):
    return max(low, min(high, value))

@dataclass
class BobBrain:
    curiosity: float = field(default_factory=lambda: random.uniform(0.15, 0.95))
    speed: float = field(default_factory=lambda: random.uniform(0.12, 0.28))
    boldness: float = field(default_factory=lambda: random.uniform(0.15, 0.85))
    score: int = 0
    feedback_count: int = 0
    # Every action-feature connection starts randomly. This is Bob's actual policy.
    weights: list = field(default_factory=lambda: [
        [random.uniform(-0.35, 0.35) for _ in range(FEATURES)]
        for _ in range(ACTIONS)
    ])

    def probabilities(self, features):
        logits = [
            sum(w * f for w, f in zip(row, features))
            for row in self.weights
        ]
        peak = max(logits)
        values = [math.exp(clamp(v - peak, -20, 20)) for v in logits]
        total = sum(values)
        return [v / total for v in values]

    def choose_action(self, features):
        probabilities = self.probabilities(features)
        pick = random.random()
        cumulative = 0.0
        for index, probability in enumerate(probabilities):
            cumulative += probability
            if pick <= cumulative:
                return index, probabilities
        return ACTIONS - 1, probabilities

    def learn(self, experiences, positive):
        if not experiences:
            return
        reward = 1.0 if positive else -1.0
        # Policy-gradient update: reward makes successful choices more likely
        # in similar situations; scolding makes them less likely.
        rate = 0.035
        for features, action, probabilities, age_weight in experiences:
            strength = reward * age_weight
            for index in range(ACTIONS):
                advantage = (1.0 if index == action else 0.0) - probabilities[index]
                for feature_index, feature in enumerate(features):
                    self.weights[index][feature_index] += (
                        rate * strength * advantage * feature
                    )
                    self.weights[index][feature_index] = clamp(
                        self.weights[index][feature_index], -4.0, 4.0
                    )
        self.score += 1 if positive else -1
        self.feedback_count += 1
        # Small personality adjustments are secondary; the policy weights learn the behavior.
        direction = 1 if positive else -1
        self.curiosity = clamp(self.curiosity + direction * 0.005, 0.02, 1.0)
        self.boldness = clamp(self.boldness + direction * 0.004, 0.0, 1.0)

    def to_dict(self):
        return {
            "version": 3, "curiosity": self.curiosity, "speed": self.speed,
            "boldness": self.boldness, "score": self.score,
            "feedback_count": self.feedback_count, "weights": self.weights
        }

    @classmethod
    def from_dict(cls, data):
        version = data.get("version")
        if version not in (2, 3):
            raise ValueError("Unsupported brain version")
        brain = cls(
            curiosity=clamp(float(data["curiosity"]), 0.02, 1.0),
            speed=clamp(float(data["speed"]), 0.06, 0.35),
            boldness=clamp(float(data["boldness"]), 0.0, 1.0),
            score=int(data.get("score", 0)),
            feedback_count=int(data.get("feedback_count", 0))
        )
        if version == 3:
            weights = data.get("weights")
            if (not isinstance(weights, list) or len(weights) != ACTIONS
                    or any(not isinstance(row, list) or len(row) != FEATURES for row in weights)):
                raise ValueError("Invalid policy weights")
            brain.weights = [[clamp(float(v), -4.0, 4.0) for v in row] for row in weights]
        return brain
