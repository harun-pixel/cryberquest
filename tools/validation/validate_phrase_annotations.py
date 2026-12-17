"""Validate curated phrase annotations against the immutable case artifacts."""
from __future__ import annotations
import argparse, json
from pathlib import Path

VALID_CLASSES = {"sender_domain", "url", "sensitive_action", "urgency", "contextual_inconsistency", "legitimate_context"}
VALID_SKILLS = {"sender_verification", "url_verification", "social_engineering", "safe_decision"}

def validate(cases_path: Path, annotations_path: Path) -> dict:
    cases = {c["case_id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))}
    annotations = json.loads(annotations_path.read_text(encoding="utf-8"))
    errors, rows, seen = [], [], set()
    for entry in annotations:
        cid = entry.get("case_id")
        case = cases.get(cid)
        if not case:
            errors.append(f"unknown case ID: {cid}"); continue
        entry_field = entry.get("artifact_field", "message")
        if entry_field not in case:
            errors.append(f"{cid}: missing source artifact field {entry_field}"); continue
        text = case.get(entry_field, "")
        local, required = set(), []
        for item in entry.get("annotations", []):
            pid = item.get("phrase_id")
            if pid in seen or pid in local: errors.append(f"duplicate phrase ID: {pid}")
            seen.add(pid); local.add(pid)
            field = item.get("artifact_field", entry_field)
            if field not in case:
                errors.append(f"{cid}/{pid}: missing source artifact field {field}")
            source_text = case[field] if field in case else text
            start, end, phrase = item.get("start_offset"), item.get("end_offset"), item.get("phrase_text", "")
            if not phrase: errors.append(f"{cid}/{pid}: empty phrase text")
            if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start or end > len(source_text): errors.append(f"{cid}/{pid}: invalid span")
            elif source_text[start:end] != phrase: errors.append(f"{cid}/{pid}: span text mismatch")
            if item.get("classification") not in VALID_CLASSES: errors.append(f"{cid}/{pid}: invalid classification")
            if item.get("skill") is not None and item["skill"] not in VALID_SKILLS: errors.append(f"{cid}/{pid}: invalid skill")
            if not item.get("provenance"): errors.append(f"{cid}/{pid}: missing provenance")
            if not item.get("required") and not item.get("distractor_rationale"):
                errors.append(f"{cid}/{pid}: distractor rationale required")
            evidence_ids = item.get("evidence_ids", [])
            valid_evidence = set(case.get("evidence_key", [])) | {x.get("id") for x in case.get("evidence_options", [])}
            if any(eid not in valid_evidence for eid in evidence_ids): errors.append(f"{cid}/{pid}: unknown evidence ID")
            if entry.get("status") == "READY":
                if item.get("adjudication_status") == "REQUIRED" and not evidence_ids: errors.append(f"{cid}/{pid}: required READY phrase needs evidence mapping")
                if item.get("adjudication_status") == "REQUIRED" and not item.get("adjudication_rationale"): errors.append(f"{cid}/{pid}: READY phrase needs adjudication metadata")
            if item.get("required"): required.append(pid)
        spans = sorted((a.get("start_offset", -1), a.get("end_offset", -1), a.get("phrase_id")) for a in entry.get("annotations", []))
        for first, second in zip(spans, spans[1:]):
            if second[0] < first[1]: errors.append(f"{cid}: overlapping spans {first[2]} and {second[2]}")
        critical = any(cid in e for e in errors)
        readiness = entry.get("status") if not critical else "INVALID"
        rows.append({"case_id": cid, "required_phrases": len(required), "distractors": sum(not a.get("required") for a in entry.get("annotations", [])), "status": entry.get("status"), "span_integrity": not any(cid in e and ("mismatch" in e or "invalid span" in e) for e in errors), "readiness": readiness})
    return {"cases_inspected": len(cases), "annotated_cases": len(rows), "errors": errors, "rows": rows, "status": "PASS" if not errors else "FAIL"}

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--cases", type=Path, default=Path("data/cases/missions.json")); parser.add_argument("--annotations", type=Path, default=Path("data/cases/phrase_annotations.json")); args = parser.parse_args()
    result = validate(args.cases, args.annotations)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 1)

if __name__ == "__main__": main()
