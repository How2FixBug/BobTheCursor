"""Bob's randomly initialized action policy and feedback learning."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
import random

ACTIONS = 8
FEATURES = 12

def clamp(value, low, high):
    return max(low, min(high, value))

@dataclass
class BobBrain:
    curiosity: float = field(default_factory=lambda: random.uniform(0.15, 0.95))
    speed: float = field(default_factory=lambda: random.uniform(0.12, 0.28))
    boldness: float = field(default_factory=lambda: random.uniform(0.15, 0.85))
    score: int = 0
    feedback_count: int = 0
    reward_baseline: float = 0.0
    weights: list = field(default_factory=lambda: [
        [random.uniform(-0.35, 0.35) for _ in range(FEATURES)]
        for _ in range(ACTIONS)
    ])

    def probabilities(self, features):
        logits = [sum(w * f for w, f in zip(row, features)) for row in self.weights]
        peak = max(logits)
        values = [math.exp(clamp(v - peak, -20, 20)) for v in logits]
        total = sum(values)
        return [v / total for v in values]

    def choose_action(self, features):
        probabilities = self.probabilities(features)
        pick, cumulative = random.random(), 0.0
        for index, probability in enumerate(probabilities):
            cumulative += probability
            if pick <= cumulative:
                return index, probabilities
        return ACTIONS - 1, probabilities

    def _policy_update(self, experiences, advantages, rate):
        for (features, action, probabilities), advantage in zip(experiences, advantages):
            advantage = clamp(advantage, -1.5, 1.5)
            for index in range(ACTIONS):
                direction = (1.0 if index == action else 0.0) - probabilities[index]
                for feature_index, feature in enumerate(features):
                    self.weights[index][feature_index] = clamp(
                        self.weights[index][feature_index] + rate * advantage * direction * feature,
                        -4.0, 4.0
                    )

    def learn(self, experiences, positive):
        """Explicit human feedback: reinforce or discourage recent decisions."""
        if not experiences:
            return
        prepared, advantages = [], []
        for item in experiences:
            features, action, probabilities, age_weight = item[:4]
            prepared.append((features, action, probabilities))
            advantages.append((1.0 if positive else -1.0) * age_weight)
        self._policy_update(prepared, advantages, 0.025)
        self.score += 1 if positive else -1
        self.feedback_count += 1

    def learn_rewards(self, experiences, returns):
        """Learn from per-step goal rewards using a moving baseline."""
        if not experiences:
            return
        prepared = [(e[0], e[1], e[2]) for e in experiences]
        advantages = []
        for value in returns:
            value = clamp(float(value), -2.0, 2.0)
            advantage = value - self.reward_baseline
            advantages.append(advantage)
            self.reward_baseline = 0.98 * self.reward_baseline + 0.02 * value
        self._policy_update(prepared, advantages, 0.018)
        self.feedback_count += 1
        self.score += sum(1 if value > 0.05 else -1 if value < -0.05 else 0 for value in returns)

    def to_dict(self):
        return {
            "version": 6, "curiosity": self.curiosity, "speed": self.speed,
            "boldness": self.boldness, "score": self.score,
            "feedback_count": self.feedback_count, "reward_baseline": self.reward_baseline,
            "weights": self.weights
        }

    @classmethod
    def from_dict(cls, data):
        version = data.get("version")
        if version not in (2, 3, 4, 5, 6):
            raise ValueError("Unsupported brain version")
        brain = cls(
            curiosity=clamp(float(data["curiosity"]), 0.02, 1.0),
            speed=clamp(float(data["speed"]), 0.06, 0.35),
            boldness=clamp(float(data["boldness"]), 0.0, 1.0),
            score=int(data.get("score", 0)),
            feedback_count=int(data.get("feedback_count", 0)),
            reward_baseline=clamp(float(data.get("reward_baseline", 0.0)), -2.0, 2.0)
        )
        if version in (3, 4, 5, 6):
            weights = data.get("weights")
            old_features = 6 if version in (3, 4) else 8 if version == 5 else FEATURES
            if (not isinstance(weights, list) or len(weights) != ACTIONS
                    or any(not isinstance(row, list) or len(row) != old_features for row in weights)):
                raise ValueError("Invalid policy weights")
            # Preserve existing learned weights; newly added wall-awareness inputs start neutral.
            brain.weights = [
                [clamp(float(v), -4.0, 4.0) for v in row] + ([0.0] * (FEATURES - old_features))
                for row in weights
            ]
        return brain
