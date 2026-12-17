"""Explainable, configuration-driven difficulty recommendations.

This module is deliberately pure and does not mutate BKT state or player data.
It provides the S05 orchestration foundation while the existing selector remains
backward compatible.
"""

from dataclasses import dataclass
from typing import Mapping


DIFFICULTY_LEVELS = (1, 2, 3, 4)


@dataclass(frozen=True)
class DifficultyPolicy:
    min_observations_for_change: int = 3
    mastery_to_advance: float = 0.80
    mastery_to_reduce: float = 0.45
    error_rate_to_reduce: float = 0.50
    retention_interval: int = 3


@dataclass(frozen=True)
class DifficultyDecision:
    level: int
    reason: str
    target_skill: str


def recommend_difficulty(
    target_skill: str,
    mastery: float,
    observations: int,
    recent_error_rate: float,
    previous_level: int = 1,
    policy: DifficultyPolicy | None = None,
) -> DifficultyDecision:
    policy = policy or DifficultyPolicy()
    current = max(1, min(4, int(previous_level)))
    if observations < policy.min_observations_for_change:
        return DifficultyDecision(current, "insufficient_observations_hold_level", target_skill)
    if recent_error_rate >= policy.error_rate_to_reduce or mastery < policy.mastery_to_reduce:
        return DifficultyDecision(max(1, current - 1), "repeated_errors_or_low_mastery", target_skill)
    if mastery >= policy.mastery_to_advance and recent_error_rate < 0.25:
        return DifficultyDecision(min(4, current + 1), "consistent_mastery_supports_progression", target_skill)
    return DifficultyDecision(current, "stable_level_for_consistency_check", target_skill)


def error_rate(correct: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return max(0.0, min(1.0, (total - correct) / total))
