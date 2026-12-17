"""Isolated SQLite repository for :class:`PlayerBehaviorEvent`.

This repository is intentionally opt-in and is not wired into production
submission flows in S05.2. It owns only the behavior_events table.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Iterable

from src.player.events import PlayerBehaviorEvent


class EventValidationError(ValueError):
    pass


class DuplicateEventError(ValueError):
    pass


class PlayerBehaviorEventRepository:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS behavior_events (
                    event_id TEXT PRIMARY KEY,
                    payload_hash TEXT NOT NULL,
                    player_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    case_id TEXT NOT NULL,
                    case_provenance TEXT NOT NULL,
                    category TEXT NOT NULL,
                    difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 1 AND 4),
                    tested_skills TEXT NOT NULL,
                    selected_phrases TEXT NOT NULL,
                    phrase_answer_key TEXT NOT NULL,
                    selected_evidence TEXT NOT NULL,
                    evidence_answer_key TEXT NOT NULL,
                    selected_action TEXT,
                    action_answer_key TEXT,
                    completion_status TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    response_time_ms INTEGER,
                    false_positive_count INTEGER NOT NULL,
                    false_negative_count INTEGER NOT NULL,
                    correct_decision INTEGER,
                    rubric_version TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    synthetic INTEGER NOT NULL CHECK (synthetic IN (0, 1))
                    ,ground_truth_label TEXT
                    ,predicted_label TEXT
                    ,skill_outcomes TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_behavior_player_time ON behavior_events(player_id, timestamp DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_behavior_session_time ON behavior_events(session_id, timestamp DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_behavior_case_time ON behavior_events(case_id, timestamp DESC)")
            existing_columns = {row[1] for row in conn.execute("PRAGMA table_info(behavior_events)")}
            for column in ("ground_truth_label", "predicted_label", "skill_outcomes"):
                if column not in existing_columns:
                    conn.execute(f"ALTER TABLE behavior_events ADD COLUMN {column} TEXT")

    @staticmethod
    def _payload(event: PlayerBehaviorEvent) -> dict:
        return event.to_dict()

    @classmethod
    def _hash(cls, event: PlayerBehaviorEvent) -> str:
        raw = json.dumps(cls._payload(event), sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _validate(event: PlayerBehaviorEvent) -> None:
        errors = event.validate()
        if errors:
            raise EventValidationError("; ".join(errors))

    def save_event(self, event: PlayerBehaviorEvent) -> str:
        self._validate(event)
        payload_hash = self._hash(event)
        values = self._payload(event)
        columns = ("event_id", "payload_hash", "player_id", "session_id", "case_id", "case_provenance", "category", "difficulty", "tested_skills", "selected_phrases", "phrase_answer_key", "selected_evidence", "evidence_answer_key", "selected_action", "action_answer_key", "completion_status", "attempt_number", "response_time_ms", "false_positive_count", "false_negative_count", "correct_decision", "rubric_version", "timestamp", "synthetic", "ground_truth_label", "predicted_label", "skill_outcomes")
        row = [event.event_id, payload_hash, values["player_id"], values["session_id"], values["case_id"], values["case_provenance"], values["category"], values["difficulty"]]
        row += [json.dumps(values[key], separators=(",", ":")) for key in ("tested_skills", "selected_phrases", "phrase_answer_key", "selected_evidence", "evidence_answer_key")]
        row += [values[key] for key in ("selected_action", "action_answer_key", "completion_status", "attempt_number", "response_time_ms", "false_positive_count", "false_negative_count", "correct_decision", "rubric_version", "timestamp")]
        row += [int(values["synthetic"]), values["ground_truth_label"], values["predicted_label"], json.dumps(values["skill_outcomes"], separators=(",", ":")) if values["skill_outcomes"] is not None else None]
        placeholders = ",".join("?" for _ in columns)
        with self._connect() as conn:
            existing = conn.execute("SELECT payload_hash FROM behavior_events WHERE event_id = ?", (event.event_id,)).fetchone()
            if existing:
                if existing["payload_hash"] == payload_hash:
                    raise DuplicateEventError("identical event already exists")
                raise DuplicateEventError("event_id already exists with a different payload")
            try:
                conn.execute(f"INSERT INTO behavior_events ({','.join(columns)}) VALUES ({placeholders})", row)
            except sqlite3.IntegrityError as exc:
                # Another connection may have won the same event_id race.
                winner = conn.execute("SELECT payload_hash FROM behavior_events WHERE event_id = ?", (event.event_id,)).fetchone()
                if winner:
                    if winner["payload_hash"] == payload_hash:
                        raise DuplicateEventError("identical event already exists") from exc
                    raise DuplicateEventError("event_id already exists with a different payload") from exc
                raise
        return event.event_id

    def _read(self, query: str, params: tuple = ()) -> list[PlayerBehaviorEvent]:
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_event(row) for row in rows]

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> PlayerBehaviorEvent:
        data = dict(row)
        for key in ("tested_skills", "selected_phrases", "phrase_answer_key", "selected_evidence", "evidence_answer_key"):
            data[key] = json.loads(data[key])
        data["synthetic"] = bool(data["synthetic"])
        if data.get("skill_outcomes") is not None:
            data["skill_outcomes"] = json.loads(data["skill_outcomes"])
        return PlayerBehaviorEvent.from_dict(data)

    def get_event(self, event_id: str) -> PlayerBehaviorEvent | None:
        events = self._read("SELECT * FROM behavior_events WHERE event_id = ?", (event_id,))
        return events[0] if events else None

    def _query(self, field: str, value: str, *, synthetic: bool | None, limit: int) -> list[PlayerBehaviorEvent]:
        if limit < 1:
            raise ValueError("limit must be positive")
        clauses = [f"{field} = ?"]
        params: list = [value]
        if synthetic is not None:
            clauses.append("synthetic = ?")
            params.append(int(synthetic))
        params.append(limit)
        return self._read(f"SELECT * FROM behavior_events WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC, event_id DESC LIMIT ?", tuple(params))

    def get_events_by_player(self, player_id: str, *, synthetic: bool = False, limit: int = 1000) -> list[PlayerBehaviorEvent]:
        return self._query("player_id", player_id, synthetic=synthetic, limit=limit)

    def get_events_by_session(self, session_id: str, *, synthetic: bool | None = None, limit: int = 1000) -> list[PlayerBehaviorEvent]:
        return self._query("session_id", session_id, synthetic=synthetic, limit=limit)

    def get_events_by_case(self, case_id: str, *, synthetic: bool | None = None, limit: int = 1000) -> list[PlayerBehaviorEvent]:
        return self._query("case_id", case_id, synthetic=synthetic, limit=limit)

    def count_events(self, *, player_id: str | None = None, synthetic: bool | None = None) -> int:
        clauses, params = [], []
        if player_id is not None:
            clauses.append("player_id = ?"); params.append(player_id)
        if synthetic is not None:
            clauses.append("synthetic = ?"); params.append(int(synthetic))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            return int(conn.execute(f"SELECT COUNT(*) FROM behavior_events{where}", tuple(params)).fetchone()[0])
