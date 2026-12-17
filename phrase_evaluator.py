"""Isolated phrase/evidence selection evaluator for S05.5.

This module evaluates supplied, server-resolved annotations only. It is not
connected to scoring routes or the production investigation UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


class PhraseEvaluationError(ValueError):
    pass


@dataclass(frozen=True)
class EvidencePhrase:
    phrase_id: str
    case_id: str
    text: str
    classification: str
    required: bool
    skill: str | None = None
    provenance: str = "curated"


@dataclass(frozen=True)
class PhraseEvaluation:
    case_id: str
    contract_version: str
    tp: int
    fp: int
    fn: int
    tn: int | None
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None
    status: str
    selected_phrase_ids: tuple[str, ...]
    skill_outcomes: dict[str, bool] | None


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def evaluate_phrase_selection(
    case_id: str,
    selected_phrase_ids: Iterable[str],
    answer_key_phrase_ids: Iterable[str],
    distractor_phrase_ids: Iterable[str] | None,
    *,
    evidence_catalog: Iterable[EvidencePhrase],
    contract_version: str = "s05.5-v1",
) -> PhraseEvaluation:
    """Evaluate one submission against server-resolved phrase annotations."""
    catalog = list(evidence_catalog)
    if any(item.case_id != case_id for item in catalog):
        raise PhraseEvaluationError("evidence catalog contains a phrase from another case")
    by_id = {item.phrase_id: item for item in catalog}
    if len(by_id) != len(catalog):
        raise PhraseEvaluationError("duplicate phrase IDs in evidence catalog")

    selected = set(selected_phrase_ids)
    key = set(answer_key_phrase_ids)
    if len(selected) != len(tuple(selected_phrase_ids)):
        # The set is authoritative: duplicates cannot inflate TP.
        pass
    if not selected.issubset(by_id):
        raise PhraseEvaluationError("selected phrase ID is unknown for this case")
    if not key:
        return PhraseEvaluation(case_id, contract_version, 0, 0, 0, None, None, None, None, None, "unavailable", tuple(sorted(selected)), None)
    if not key.issubset(by_id):
        raise PhraseEvaluationError("answer key contains unknown phrase ID")

    distractors = None if distractor_phrase_ids is None else set(distractor_phrase_ids)
    if distractors is not None:
        if not distractors.issubset(by_id) or distractors & key:
            raise PhraseEvaluationError("invalid distractor universe")
        if distractors | key != set(by_id):
            raise PhraseEvaluationError("distractor universe must cover every catalog phrase")

    tp = len(selected & key)
    fp = len(selected - key)
    fn = len(key - selected)
    tn = len(distractors - selected) if distractors is not None else None
    specificity = _ratio(tn, tn + fp) if tn is not None else None
    skill_outcomes = _skill_outcomes(selected, key, by_id)
    return PhraseEvaluation(
        case_id, contract_version, tp, fp, fn, tn,
        _ratio(tp, tp + fp), _ratio(tp, tp + fn), _ratio(2 * tp, 2 * tp + fp + fn),
        specificity, "available" if distractors is not None else "partial_no_tn", tuple(sorted(selected)), skill_outcomes,
    )


def _skill_outcomes(selected: set[str], key: set[str], catalog: dict[str, EvidencePhrase]) -> dict[str, bool] | None:
    skills = {catalog[item].skill for item in key if catalog[item].skill}
    if not skills:
        return None
    outcomes = {}
    for skill in skills:
        required = {item for item in key if catalog[item].skill == skill}
        outcomes[skill] = required.issubset(selected) and not any(
            item in selected and catalog[item].skill == skill and item not in key for item in catalog
        )
    return outcomes
