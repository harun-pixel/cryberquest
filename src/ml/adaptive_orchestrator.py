"""Explainable isolated adaptive-difficulty orchestration for S05.4.

The orchestrator consumes an analytics profile and candidate metadata. It does
not read/write BKT state and is not connected to the production selector.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.ml.adaptive_difficulty import DifficultyDecision, DifficultyPolicy, recommend_difficulty
from src.ml.bkt import SKILLS


@dataclass(frozen=True)
class AdaptiveRecommendation:
    target_skill: str | None
    current_difficulty: int
    recommended_difficulty: int
    category: str | None
    scenario_type: str | None
    case_id: str | None
    reason_codes: tuple[str, ...]
    data_sufficient: bool
    source: str


class AdaptiveDifficultyOrchestrator:
    def __init__(self, policy: DifficultyPolicy | None = None, min_coverage: int = 1):
        self.policy = policy or DifficultyPolicy()
        self.min_coverage = max(0, min_coverage)

    def recommend(self, profile: dict, *, current_levels: dict[str, int] | None = None,
                  completed_case_ids: set[str] | None = None,
                  candidates: list[dict] | None = None) -> AdaptiveRecommendation:
        current_levels = current_levels or {}
        completed = completed_case_ids or set()
        candidates = [c for c in (candidates or []) if c.get("case_id") not in completed]
        skills = profile.get("skills", {})
        reasons: list[str] = []

        missing = [s for s in SKILLS if skills.get(s, {}).get("status") == "unavailable"]
        target = self._target_skill(skills, missing, reasons)
        if target is None:
            return AdaptiveRecommendation(None, 1, 1, None, None, None, tuple(reasons or ["NO_VALID_SKILL_INPUT"]), False, "curated")

        skill = skills[target]
        current = max(1, min(4, current_levels.get(target, 1)))
        if skill.get("status") == "unavailable":
            reasons.append("MISSING_SKILL_OUTCOME")
            data_sufficient = False
            level = current
        else:
            result: DifficultyDecision = recommend_difficulty(
                target, profile_value(skill, "mastery_bkt"), skill.get("outcome_observation_count", 0),
                _skill_error_rate(skill), current, self.policy
            )
            level = result.level
            data_sufficient = not skill.get("low_sample", True)
            if result.reason == "insufficient_observations_hold_level": reasons.append("LOW_OBSERVATION")
            elif result.reason == "repeated_errors_or_low_mastery": reasons.append("REPEATED_SKILL_ERROR")
            elif result.reason == "consistent_mastery_supports_progression": reasons.append("HIGH_MASTERY_CONSISTENT")
            else: reasons.append("PERFORMANCE_STABLE")
            if skill.get("low_sample", True):
                reasons.append("LOW_OBSERVATION")

        candidate = self._candidate(candidates, target, level)
        if candidate is None and candidates:
            candidate = candidates[0]
            reasons.append("CANDIDATE_FALLBACK")
        if candidate is None:
            reasons.append("NO_CANDIDATE_AVAILABLE")
        return AdaptiveRecommendation(
            target, current, level, candidate.get("category") if candidate else None,
            candidate.get("scenario_type") if candidate else None,
            candidate.get("case_id") if candidate else None, tuple(dict.fromkeys(reasons)),
            data_sufficient, "curated",
        )

    def _target_skill(self, skills, missing, reasons):
        observed = [s for s in SKILLS if skills.get(s, {}).get("outcome_observation_count", 0) > 0]
        missing_observed = [s for s in missing if skills.get(s, {}).get("observation_count", 0) > 0]
        if missing_observed:
            reasons.append("MISSING_SKILL_OUTCOME")
            return min(missing_observed, key=lambda s: SKILLS.index(s))
        coverage_missing = [s for s in SKILLS if skills.get(s, {}).get("observation_count", 0) < self.min_coverage]
        if coverage_missing:
            reasons.append("SKILL_COVERAGE_REQUIRED")
            return min(coverage_missing, key=lambda s: SKILLS.index(s))
        if not observed:
            if missing: reasons.append("MISSING_SKILL_OUTCOME")
            return None
        return min(observed, key=lambda s: (skills[s].get("accuracy") is None, skills[s].get("accuracy", 1), SKILLS.index(s)))

    @staticmethod
    def _candidate(candidates, target, level):
        matching = [c for c in candidates if target in c.get("tested_skills", []) and c.get("difficulty", level) == level]
        if not matching:
            matching = [c for c in candidates if target in c.get("tested_skills", [])]
        return sorted(matching, key=lambda c: c.get("case_id", ""))[0] if matching else None


def profile_value(skill: dict, key: str) -> float:
    value = skill.get(key)
    return float(value) if isinstance(value, (int, float)) else 0.0


def _skill_error_rate(skill: dict) -> float:
    count = skill.get("outcome_observation_count", 0)
    incorrect = skill.get("incorrect_count", 0)
    return (incorrect / count) if count else 0.0
