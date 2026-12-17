"""Validated player-behavior event contract for S05.

The contract is serialization-ready but does not write to the production DB.
That separation prevents an unreviewed schema migration from changing player
progress during the foundation phase.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any
import uuid
from dataclasses import fields


@dataclass(frozen=True)
class PlayerBehaviorEvent:
    player_id: str
    session_id: str
    case_id: str
    case_provenance: str
    category: str
    difficulty: int
    tested_skills: tuple[str, ...]
    selected_phrases: tuple[str, ...] = ()
    phrase_answer_key: tuple[str, ...] = ()
    selected_evidence: tuple[str, ...] = ()
    evidence_answer_key: tuple[str, ...] = ()
    selected_action: str | None = None
    action_answer_key: str | None = None
    completion_status: str = "completed"
    attempt_number: int = 1
    response_time_ms: int | None = None
    false_positive_count: int = 0
    false_negative_count: int = 0
    correct_decision: bool | None = None
    rubric_version: str = "s05-v1"
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    synthetic: bool = False
    ground_truth_label: str | None = None
    predicted_label: str | None = None
    skill_outcomes: dict[str, bool] | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.player_id or not self.session_id or not self.case_id:
            errors.append("player_id, session_id, and case_id are required")
        if self.difficulty not in (1, 2, 3, 4):
            errors.append("difficulty must be between 1 and 4")
        if self.attempt_number < 1:
            errors.append("attempt_number must be positive")
        if self.completion_status not in {"completed", "incomplete", "abandoned"}:
            errors.append("invalid completion_status")
        if self.false_positive_count < 0 or self.false_negative_count < 0:
            errors.append("error counts cannot be negative")
        if self.response_time_ms is not None and self.response_time_ms < 0:
            errors.append("response_time_ms cannot be negative")
        if self.synthetic and self.player_id.startswith("real-"):
            errors.append("synthetic events cannot use real-player identifiers")
        labels = {self.ground_truth_label, self.predicted_label} - {None}
        if labels - {"phishing", "legitimate"}:
            errors.append("ground_truth_label and predicted_label must be phishing or legitimate")
        if self.skill_outcomes and not set(self.skill_outcomes).issubset(set(self.tested_skills)):
            errors.append("skill_outcomes may only reference tested_skills")
        return errors

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tested_skills"] = list(self.tested_skills)
        for key in ("selected_phrases", "phrase_answer_key", "selected_evidence", "evidence_answer_key"):
            data[key] = list(data[key])
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlayerBehaviorEvent":
        """Rebuild an event from the stable serialized representation."""
        names = {item.name for item in fields(cls)}
        values = {key: value for key, value in data.items() if key in names}
        for key in ("tested_skills", "selected_phrases", "phrase_answer_key", "selected_evidence", "evidence_answer_key"):
            if key in values:
                values[key] = tuple(values[key] or ())
        return cls(**values)
