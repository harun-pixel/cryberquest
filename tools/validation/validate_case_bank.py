"""Structural validation for the CyberQuest challenge bank.

This tool is intentionally read-only. It validates case contracts before a
case can be admitted to an active challenge queue; it does not generate,
rewrite, or activate cases.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = {
    "case_id", "title", "character", "artifact_type", "message",
    "evidence_options", "evidence_key", "action_options", "action_key",
    "reasoning_rubric", "consequence", "skill_mapping", "skills_tested",
}
REQUIRED_CHARACTER_FIELDS = {"name", "role", "dialogue"}
REQUIRED_PROVENANCE_VALUES = {"curated", "template-generated", "ai-generated"}


def validate_case(case: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    case_id = case.get("case_id", "<missing-case-id>")
    missing = REQUIRED_FIELDS - set(case)
    errors.extend(f"{case_id}: missing field {field}" for field in sorted(missing))

    character = case.get("character")
    if not isinstance(character, dict):
        errors.append(f"{case_id}: character must be an object")
    else:
        errors.extend(
            f"{case_id}: missing character field {field}"
            for field in sorted(REQUIRED_CHARACTER_FIELDS - set(character))
        )

    evidence = case.get("evidence_options", [])
    evidence_ids = [item.get("id") for item in evidence if isinstance(item, dict)]
    if len(evidence_ids) != len(set(evidence_ids)):
        errors.append(f"{case_id}: duplicate evidence IDs")
    if not set(case.get("evidence_key", [])).issubset(set(evidence_ids)):
        errors.append(f"{case_id}: evidence_key contains unknown evidence ID")

    actions = case.get("action_options", [])
    action_ids = [item.get("id") for item in actions if isinstance(item, dict)]
    if len(action_ids) != len(set(action_ids)):
        errors.append(f"{case_id}: duplicate action IDs")
    if case.get("action_key") not in action_ids:
        errors.append(f"{case_id}: action_key is not an available action")

    consequences = case.get("consequence", {})
    if set(action_ids) - set(consequences):
        errors.append(f"{case_id}: consequence missing an action outcome")
    for action_id, outcome in consequences.items():
        if not isinstance(outcome, dict) or not {"title", "impact", "is_safe"}.issubset(outcome):
            errors.append(f"{case_id}: malformed consequence for action {action_id}")

    provenance = case.get("provenance")
    if provenance is not None and provenance not in REQUIRED_PROVENANCE_VALUES:
        errors.append(f"{case_id}: unsupported provenance {provenance!r}")

    mapping = case.get("skill_mapping", {})
    if not set(mapping).issubset(set(evidence_ids)):
        errors.append(f"{case_id}: skill_mapping references unknown evidence ID")
    return errors


def validate_bank(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        return [], ["case bank root must be a JSON array"]
    errors: list[str] = []
    seen: set[str] = set()
    for case in payload:
        if not isinstance(case, dict):
            errors.append("case entry must be an object")
            continue
        case_id = case.get("case_id")
        if case_id in seen:
            errors.append(f"{case_id}: duplicate case ID")
        seen.add(case_id)
        errors.extend(validate_case(case))
    return payload, errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path, default=Path("data/cases/missions.json"))
    args = parser.parse_args()
    cases, errors = validate_bank(args.path)
    print(f"cases={len(cases)}")
    if errors:
        print(f"status=FAIL errors={len(errors)}")
        print("\n".join(errors))
        return 1
    print("status=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
