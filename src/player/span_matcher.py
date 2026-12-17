"""Server-side text-span matching for the isolated phrase investigation pilot."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable


class SpanSelectionError(ValueError):
    pass


@dataclass(frozen=True)
class TextSelection:
    selection_id: str
    case_id: str
    artifact_field: str
    start_offset: int
    end_offset: int
    selected_text: str
    style: str


@dataclass(frozen=True)
class SpanMatch:
    selection_id: str
    phrase_id: str | None
    status: str
    reason: str


_STYLES = {"highlight", "underline", "circle"}


def _trim_boundary(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and (text[start].isspace() or text[start] in ".,;:!?()[]{}"):
        start += 1
    while end > start and (text[end - 1].isspace() or text[end - 1] in ".,;:!?()[]{}"):
        end -= 1
    return start, end


def _canonical(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def validate_selection(raw: dict, *, case_id: str, source_text: str) -> TextSelection:
    try:
        start, end = int(raw["start_offset"]), int(raw["end_offset"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SpanSelectionError("invalid selection offsets") from exc
    if not isinstance(raw.get("selection_id"), str) or not raw["selection_id"]:
        raise SpanSelectionError("selection_id is required")
    if raw.get("case_id") != case_id:
        raise SpanSelectionError("selection belongs to another case")
    if raw.get("artifact_field") not in {"sender", "subject", "message"}:
        raise SpanSelectionError("unknown artifact field")
    if raw.get("style") not in _STYLES:
        raise SpanSelectionError("unknown selection style")
    if start < 0 or end <= start or end > len(source_text):
        raise SpanSelectionError("selection offsets are outside the source field")
    actual = source_text[start:end]
    if raw.get("selected_text") != actual:
        raise SpanSelectionError("selected text does not match source offsets")
    return TextSelection(raw["selection_id"], case_id, raw["artifact_field"], start, end, actual, raw["style"])


def match_selections(selections: Iterable[TextSelection], annotations: Iterable[dict], *, source_fields: dict[str, str]) -> tuple[list[SpanMatch], set[str], list[str]]:
    """Match selections to full annotations; return matches, matched IDs, and FP IDs."""
    unique: dict[tuple[str, int, int], TextSelection] = {}
    for selection in selections:
        unique.setdefault((selection.artifact_field, selection.start_offset, selection.end_offset), selection)

    matches: list[SpanMatch] = []
    matched: set[str] = set()
    false_positive_ids: list[str] = []
    for selection in sorted(unique.values(), key=lambda item: (item.artifact_field, item.start_offset, item.end_offset, item.selection_id)):
        candidates = [a for a in annotations if a.get("artifact_field", "message") == selection.artifact_field]
        full = []
        partial = False
        for annotation in candidates:
            start, end = annotation["start_offset"], annotation["end_offset"]
            s_start, s_end = _trim_boundary(source_fields[selection.artifact_field], selection.start_offset, selection.end_offset)
            a_start, a_end = _trim_boundary(source_fields[selection.artifact_field], start, end)
            if s_start <= a_start and s_end >= a_end and (s_end - s_start) == (a_end - a_start):
                full.append(annotation)
            elif max(s_start, a_start) < min(s_end, a_end):
                partial = True
        available = [a for a in full if a["phrase_id"] not in matched]
        if available:
            annotation = sorted(available, key=lambda item: item["phrase_id"])[0]
            if annotation.get("required") and annotation.get("adjudication_status") == "REQUIRED":
                matched.add(annotation["phrase_id"])
                matches.append(SpanMatch(selection.selection_id, annotation["phrase_id"], "matched", "full span"))
            elif annotation.get("adjudication_status") == "REVIEW_REQUIRED":
                matches.append(SpanMatch(selection.selection_id, annotation["phrase_id"], "review_required", "annotation is not in the official scored universe"))
            else:
                false_positive_ids.append(selection.selection_id)
                matches.append(SpanMatch(selection.selection_id, annotation["phrase_id"], "false_positive", "distractor span"))
        else:
            reason = "partial span" if partial else "no evidence span"
            false_positive_ids.append(selection.selection_id)
            matches.append(SpanMatch(selection.selection_id, None, "false_positive", reason))
    return matches, matched, false_positive_ids
