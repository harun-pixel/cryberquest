"""Deterministic behavior metrics derived from immutable player events.

This module is analytics-only: it never writes events, BKT state, or player
progress and never feeds the production adaptive selector.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from src.player.events import PlayerBehaviorEvent

SKILLS = ("sender_verification", "url_verification", "social_engineering", "safe_decision")


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _classification(selected: Iterable[str], answer_key: Iterable[str]) -> dict[str, int]:
    selected_set, key_set = set(selected), set(answer_key)
    tp = len(selected_set & key_set)
    fp = len(selected_set - key_set)
    fn = len(key_set - selected_set)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": 0}


def _prf(counts: dict[str, int], *, distractor_count: int | None = None) -> dict:
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    tn = max(0, distractor_count - fp - tp) if distractor_count is not None else None
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    f1 = _ratio(2 * tp, 2 * tp + fp + fn)
    return {**counts, "tn": tn, "precision": precision, "recall": recall, "f1": f1,
            "status": "available" if precision is not None or recall is not None else "unavailable"}


def _event_metrics(events: list[PlayerBehaviorEvent]) -> dict:
    completed = [e for e in events if e.completion_status == "completed"]
    decisions = [e for e in completed if e.correct_decision is not None]
    correct = sum(bool(e.correct_decision) for e in decisions)
    fp = sum(e.false_positive_count for e in decisions)
    fn = sum(e.false_negative_count for e in decisions)
    labeled = [e for e in completed if e.ground_truth_label and e.predicted_label]
    tp = sum(e.ground_truth_label == e.predicted_label == "phishing" for e in labeled)
    fp_std = sum(e.ground_truth_label == "legitimate" and e.predicted_label == "phishing" for e in labeled)
    fn_std = sum(e.ground_truth_label == "phishing" and e.predicted_label == "legitimate" for e in labeled)
    tn = sum(e.ground_truth_label == e.predicted_label == "legitimate" for e in labeled)
    return {
        "completed_cases": len(completed),
        "decision_observations": len(decisions),
        "correct_decisions": correct,
        "incorrect_decisions": len(decisions) - correct,
        "decision_accuracy": _ratio(correct, len(decisions)),
        "recorded_false_positive_count": fp,
        "recorded_false_negative_count": fn,
        "standard_classification": {
            "tp": tp, "fp": fp_std, "fn": fn_std, "tn": tn,
            "labeled_observations": len(labeled),
            "precision": _ratio(tp, tp + fp_std),
            "recall": _ratio(tp, tp + fn_std),
            "f1": _ratio(2 * tp, 2 * tp + fp_std + fn_std),
            "fpr": _ratio(fp_std, fp_std + tn),
            "fnr": _ratio(fn_std, fn_std + tp),
            "status": "available" if labeled else "unavailable",
            "label_source": "event.ground_truth_label + event.predicted_label",
        },
        "incomplete_excluded": len(events) - len(completed),
    }


def _selection_metrics(events: list[PlayerBehaviorEvent], kind: str) -> dict:
    selected_name = "selected_phrases" if kind == "phrases" else "selected_evidence"
    key_name = "phrase_answer_key" if kind == "phrases" else "evidence_answer_key"
    eligible = [e for e in events if e.completion_status == "completed" and getattr(e, key_name)]
    if not eligible:
        return {"status": "unavailable", "source_event_count": 0}
    counts = {key: sum(_classification(getattr(e, selected_name), getattr(e, key_name))[key] for e in eligible)
              for key in ("tp", "fp", "fn", "tn")}
    return _prf(counts)


def _skill_metrics(events: list[PlayerBehaviorEvent], min_samples: int) -> dict:
    output = {}
    for skill in SKILLS:
        observations = []
        for event in events:
            if event.completion_status != "completed":
                continue
            # Each event contributes at most once to a skill.
            if skill in set(event.tested_skills):
                observations.append(event)
        explicit = [e for e in observations if e.skill_outcomes and skill in e.skill_outcomes]
        correct = sum(bool(e.skill_outcomes[skill]) for e in explicit)
        output[skill] = {
            "observation_count": len(observations),
            "outcome_observation_count": len(explicit),
            "correct_count": correct,
            "incorrect_count": len(explicit) - correct,
            "accuracy": _ratio(correct, len(explicit)),
            "status": "available" if explicit else "unavailable",
            "label_source": "event.skill_outcomes",
            "low_sample": len(explicit) < min_samples,
            "difficulty_distribution": dict(Counter(e.difficulty for e in observations)),
            "mastery_bkt": None,
            "false_positive_pattern": None,
            "false_negative_pattern": None,
        }
    return output


def _difficulty_metrics(events: list[PlayerBehaviorEvent], min_samples: int) -> dict:
    buckets = defaultdict(list)
    for event in events:
        if event.completion_status == "completed" and event.correct_decision is not None:
            buckets[event.difficulty].append(event)
    result = {}
    for level in (1, 2, 3, 4):
        bucket = buckets[level]
        correct = sum(bool(e.correct_decision) for e in bucket)
        result[str(level)] = {
            "observation_count": len(bucket),
            "correct_count": correct,
            "decision_accuracy_by_difficulty": _ratio(correct, len(bucket)),
            "error_rate": _ratio(len(bucket) - correct, len(bucket)),
            "low_sample": len(bucket) < min_samples,
        }
    return result


def build_behavior_profile(events: Iterable[PlayerBehaviorEvent], *, min_samples: int = 3,
                           synthetic: bool | None = None, metric_version: str = "s05.3-v1") -> dict:
    """Build a reproducible profile from an already isolated event collection."""
    source = list(events)
    if synthetic is not None:
        source = [e for e in source if e.synthetic is synthetic]
    if source and len({e.synthetic for e in source}) > 1:
        raise ValueError("mixed synthetic and real events are not valid analytics input")
    decision = _event_metrics(source)
    profile = {
        "player_id": source[0].player_id if source else None,
        "synthetic": source[0].synthetic if source else bool(synthetic),
        **decision,
        "phrase_selection": _selection_metrics(source, "phrases"),
        "evidence_selection": _selection_metrics(source, "evidence"),
        "action_selection": {
            "correct_count": decision["correct_decisions"],
            "incorrect_count": decision["incorrect_decisions"],
            "accuracy": decision["decision_accuracy"],
            "status": "available" if decision["decision_observations"] else "unavailable",
        },
        "skills": _skill_metrics(source, min_samples),
        "difficulty_performance": _difficulty_metrics(source, min_samples),
        "error_patterns": _error_patterns(source),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_event_count": len(source),
        "excluded_event_count": 0,
        "metric_version": metric_version,
        "data_quality": {
            "min_samples": min_samples,
            "empty_dataset": not bool(source),
            "phrase_metrics_limited_without_answer_key": True,
            "evidence_metrics_limited_without_answer_key": True,
        },
    }
    return profile


def _error_patterns(events: list[PlayerBehaviorEvent]) -> list[dict]:
    patterns = Counter()
    for event in events:
        if event.completion_status != "completed":
            continue
        if event.false_positive_count:
            patterns["legitimate_indicator_misclassified"] += event.false_positive_count
        if event.false_negative_count:
            patterns["suspicious_indicator_missed"] += event.false_negative_count
        if event.action_answer_key and event.selected_action != event.action_answer_key:
            patterns["unsafe_action_selected"] += 1
    return [{"pattern": name, "count": count} for name, count in sorted(patterns.items())]
