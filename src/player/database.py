"""
Player Intelligence Database - SQLite persistence layer for BKT state.

Stores:
- Player BKT state (mastery, observations)
- Investigation attempts (interaction log)
- Replay tracking (first-attempt-only enforcement)

Thread-safe with atomic transactions for concurrent request protection.
"""

import sqlite3
import json
import os
from datetime import datetime
from typing import Optional, Dict, List
from contextlib import contextmanager


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'data', 'player_intelligence.db')


def ensure_data_dir():
    """Ensure data directory exists."""
    data_dir = os.path.dirname(DB_PATH)
    os.makedirs(data_dir, exist_ok=True)


@contextmanager
def get_db_connection():
    """
    Context manager for database connections with automatic commit/rollback.
    
    Yields:
        sqlite3.Connection: Database connection with row factory
    """
    ensure_data_dir()
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database():
    """
    Initialize database schema.
    
    Tables:
    - players: Player metadata
    - bkt_state: Current BKT mastery per player per skill
    - case_completions: First-attempt tracking (replay protection)
    - investigation_attempts: Full interaction log
    """
    ensure_data_dir()
    
    with get_db_connection() as conn:
        conn.executescript('''
            -- Players table
            CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                last_active TEXT NOT NULL,
                display_name TEXT,
                email TEXT
            );
            
            -- BKT state per player per skill
            CREATE TABLE IF NOT EXISTS bkt_state (
                player_id TEXT NOT NULL,
                skill TEXT NOT NULL,
                p_known REAL NOT NULL,
                observations INTEGER NOT NULL DEFAULT 0,
                correct_count INTEGER NOT NULL DEFAULT 0,
                last_updated TEXT NOT NULL,
                PRIMARY KEY (player_id, skill),
                FOREIGN KEY (player_id) REFERENCES players(player_id) ON DELETE CASCADE
            );
            
            -- Case completion tracking (replay protection)
            CREATE TABLE IF NOT EXISTS case_completions (
                player_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                bkt_updated BOOLEAN NOT NULL DEFAULT 1,
                PRIMARY KEY (player_id, case_id),
                FOREIGN KEY (player_id) REFERENCES players(player_id) ON DELETE CASCADE
            );
            
            -- Investigation attempts log
            CREATE TABLE IF NOT EXISTS investigation_attempts (
                attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                selected_evidence TEXT NOT NULL,
                selected_action TEXT NOT NULL,
                game_score INTEGER NOT NULL,
                skill_observations TEXT,
                bkt_updated BOOLEAN NOT NULL,
                mastery_before TEXT,
                mastery_after TEXT,
                FOREIGN KEY (player_id) REFERENCES players(player_id) ON DELETE CASCADE
            );
            
            -- Indexes for common queries
            CREATE INDEX IF NOT EXISTS idx_attempts_player_case 
                ON investigation_attempts(player_id, case_id);
            CREATE INDEX IF NOT EXISTS idx_attempts_timestamp 
                ON investigation_attempts(timestamp DESC);
            CREATE INDEX IF NOT EXISTS idx_completions_player 
                ON case_completions(player_id);

            CREATE TABLE IF NOT EXISTS player_telemetry (
                telemetry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                adaptive_case_id TEXT,
                elapsed_seconds INTEGER NOT NULL DEFAULT 0,
                selected_evidence_count INTEGER NOT NULL DEFAULT 0,
                game_score INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (player_id) REFERENCES players(player_id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_telemetry_player ON player_telemetry(player_id, created_at DESC);
        ''')


def ensure_player_exists(player_id: str, display_name: str = None, email: str = None):
    """
    Ensure player record exists in database.
    
    Args:
        player_id: Player identifier
        display_name: Optional display name
        email: Optional email
    """
    with get_db_connection() as conn:
        now = datetime.now().isoformat()
        
        conn.execute('''
            INSERT INTO players (player_id, created_at, last_active, display_name, email)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET
                last_active = ?,
                display_name = COALESCE(?, display_name),
                email = COALESCE(?, email)
        ''', (player_id, now, now, display_name, email, now, display_name, email))


def get_bkt_state(player_id: str) -> Optional[Dict]:
    """
    Retrieve BKT state for a player.
    
    Args:
        player_id: Player identifier
        
    Returns:
        dict: BKT state with structure matching src.ml.bkt format, or None if not found
    """
    with get_db_connection() as conn:
        rows = conn.execute('''
            SELECT skill, p_known, observations, correct_count, last_updated
            FROM bkt_state
            WHERE player_id = ?
        ''', (player_id,)).fetchall()
        
        if not rows:
            return None
        
        state = {}
        for row in rows:
            state[row['skill']] = {
                'p_known': row['p_known'],
                'observations': row['observations'],
                'correct_count': row['correct_count'],
                'last_updated': row['last_updated']
            }
        
        return state


def save_bkt_state(player_id: str, bkt_state: Dict):
    """
    Save BKT state for a player.
    
    Args:
        player_id: Player identifier
        bkt_state: BKT state dict from src.ml.bkt
    """
    with get_db_connection() as conn:
        for skill, data in bkt_state.items():
            conn.execute('''
                INSERT INTO bkt_state 
                    (player_id, skill, p_known, observations, correct_count, last_updated)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(player_id, skill) DO UPDATE SET
                    p_known = ?,
                    observations = ?,
                    correct_count = ?,
                    last_updated = ?
            ''', (
                player_id, skill, 
                data['p_known'], data['observations'], data['correct_count'], data['last_updated'],
                data['p_known'], data['observations'], data['correct_count'], data['last_updated']
            ))


def is_case_completed(player_id: str, case_id: str) -> bool:
    """
    Check if player has already completed a case (for replay protection).
    
    Args:
        player_id: Player identifier
        case_id: Case identifier
        
    Returns:
        bool: True if case already completed (BKT already updated)
    """
    with get_db_connection() as conn:
        result = conn.execute('''
            SELECT 1 FROM case_completions
            WHERE player_id = ? AND case_id = ?
        ''', (player_id, case_id)).fetchone()
        
        return result is not None


def log_player_telemetry(player_id: str, *, case_id: str, adaptive_case_id: str | None,
                         elapsed_seconds: int, selected_evidence_count: int, game_score: int):
    """Persist behavioral signals used by adaptive difficulty."""
    ensure_player_exists(player_id)
    with get_db_connection() as conn:
        conn.execute('''
            INSERT INTO player_telemetry
            (player_id, case_id, adaptive_case_id, elapsed_seconds,
             selected_evidence_count, game_score, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (player_id, case_id, adaptive_case_id, elapsed_seconds,
              selected_evidence_count, game_score, datetime.now().isoformat()))


def get_player_telemetry(player_id: str, limit: int = 50) -> List[Dict]:
    with get_db_connection() as conn:
        rows = conn.execute('''
            SELECT case_id, adaptive_case_id, elapsed_seconds,
                   selected_evidence_count, game_score, created_at
            FROM player_telemetry WHERE player_id = ?
            ORDER BY created_at DESC LIMIT ?
        ''', (player_id, max(1, min(200, int(limit))))).fetchall()
        return [dict(row) for row in rows]


def get_player_telemetry_summary(player_id: str) -> Dict:
    with get_db_connection() as conn:
        row = conn.execute('''
            SELECT COUNT(*) AS attempts, AVG(elapsed_seconds) AS avg_seconds,
                   AVG(selected_evidence_count) AS avg_evidence, AVG(game_score) AS avg_score
            FROM player_telemetry WHERE player_id = ?
        ''', (player_id,)).fetchone()
        return {"attempts": int(row["attempts"] or 0),
                "avg_seconds": round(float(row["avg_seconds"] or 0), 1),
                "avg_evidence": round(float(row["avg_evidence"] or 0), 1),
                "avg_score": round(float(row["avg_score"] or 0), 1)}


def mark_case_completed(player_id: str, case_id: str, bkt_updated: bool = True) -> bool:
    """
    Mark a case as completed (atomic operation for concurrency protection).
    
    Uses INSERT OR IGNORE for atomic first-attempt detection.
    
    Args:
        player_id: Player identifier
        case_id: Case identifier
        bkt_updated: Whether BKT was updated (False for Q03)
        
    Returns:
        bool: True if this was the first attempt (case was newly marked),
              False if case was already completed (replay detected)
    """
    with get_db_connection() as conn:
        cursor = conn.execute('''
            INSERT OR IGNORE INTO case_completions 
                (player_id, case_id, completed_at, bkt_updated)
            VALUES (?, ?, ?, ?)
        ''', (player_id, case_id, datetime.now().isoformat(), bkt_updated))
        
        # rowcount=1 means row was inserted (first attempt)
        # rowcount=0 means row already existed (replay)
        return cursor.rowcount > 0


def log_investigation_attempt(
    player_id: str,
    case_id: str,
    selected_evidence: List[str],
    selected_action: str,
    game_score: int,
    skill_observations: List[Dict],
    bkt_updated: bool,
    mastery_before: Optional[Dict] = None,
    mastery_after: Optional[Dict] = None
) -> int:
    """
    Log an investigation attempt.
    
    Args:
        player_id: Player identifier
        case_id: Case identifier
        selected_evidence: Evidence IDs selected
        selected_action: Action ID selected
        game_score: Total game score for this case
        skill_observations: Observations generated
        bkt_updated: Whether BKT was updated
        mastery_before: BKT state before update (optional)
        mastery_after: BKT state after update (optional)
        
    Returns:
        int: attempt_id (auto-incremented)
    """
    with get_db_connection() as conn:
        cursor = conn.execute('''
            INSERT INTO investigation_attempts
                (player_id, case_id, timestamp, selected_evidence, selected_action,
                 game_score, skill_observations, bkt_updated, mastery_before, mastery_after)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            player_id, case_id, datetime.now().isoformat(),
            json.dumps(selected_evidence), selected_action,
            game_score, json.dumps(skill_observations), bkt_updated,
            json.dumps(mastery_before) if mastery_before else None,
            json.dumps(mastery_after) if mastery_after else None
        ))
        
        return cursor.lastrowid


def get_player_attempts(player_id: str, case_id: Optional[str] = None) -> List[Dict]:
    """
    Get investigation attempts for a player.
    
    Args:
        player_id: Player identifier
        case_id: Optional case filter
        
    Returns:
        list: Attempt records
    """
    with get_db_connection() as conn:
        if case_id:
            rows = conn.execute('''
                SELECT * FROM investigation_attempts
                WHERE player_id = ? AND case_id = ?
                ORDER BY timestamp DESC
            ''', (player_id, case_id)).fetchall()
        else:
            rows = conn.execute('''
                SELECT * FROM investigation_attempts
                WHERE player_id = ?
                ORDER BY timestamp DESC
            ''', (player_id,)).fetchall()
        
        return [dict(row) for row in rows]


def get_player_stats(player_id: str) -> Dict:
    """
    Get aggregate statistics for a player.
    
    Returns:
        dict: Player statistics
    """
    with get_db_connection() as conn:
        # Count attempts
        total_attempts = conn.execute('''
            SELECT COUNT(*) as count FROM investigation_attempts
            WHERE player_id = ?
        ''', (player_id,)).fetchone()['count']
        
        # Count unique cases completed
        cases_completed = conn.execute('''
            SELECT COUNT(*) as count FROM case_completions
            WHERE player_id = ? AND bkt_updated = 1
        ''', (player_id,)).fetchone()['count']
        
        # Get BKT summary
        bkt_summary = conn.execute('''
            SELECT 
                skill,
                p_known,
                observations,
                correct_count
            FROM bkt_state
            WHERE player_id = ?
        ''', (player_id,)).fetchall()
        
        return {
            'player_id': player_id,
            'total_attempts': total_attempts,
            'cases_completed': cases_completed,
            'bkt_state': {row['skill']: dict(row) for row in bkt_summary}
        }


def get_player_mastery_history(player_id: str) -> List[Dict]:
    """
    Retrieve historical progression of BKT mastery for a player.
    Reads from investigation_attempts where bkt_updated = 1.
    
    Returns:
        list of dict: chronological sequence of attempts with mastery snapshot
    """
    with get_db_connection() as conn:
        rows = conn.execute('''
            SELECT attempt_id, case_id, timestamp, game_score, bkt_updated, mastery_before, mastery_after
            FROM investigation_attempts
            WHERE player_id = ? AND bkt_updated = 1
            ORDER BY timestamp ASC, attempt_id ASC
        ''', (player_id,)).fetchall()

        history = []
        for r in rows:
            before = json.loads(r['mastery_before']) if r['mastery_before'] else None
            after = json.loads(r['mastery_after']) if r['mastery_after'] else None
            history.append({
                'attempt_id': r['attempt_id'],
                'case_id': r['case_id'],
                'timestamp': r['timestamp'],
                'game_score': r['game_score'],
                'mastery_before': before,
                'mastery_after': after
            })
        return history


def get_all_players_mastery_distribution() -> Dict:
    """
    Retrieve BKT mastery statistics across all players in database.
    Strictly applies the Data Sufficiency rule (observations >= 2) for inclusion in average calculations.
    
    Returns:
        dict: Agregasi per skill dan ringkasan peserta
    """
    from src.ml.bkt import SKILLS

    with get_db_connection() as conn:
        # Total distinct players
        total_players_row = conn.execute('SELECT COUNT(DISTINCT player_id) as count FROM players').fetchone()
        total_players = total_players_row['count'] if total_players_row else 0

        # Total attempts logged
        total_attempts_row = conn.execute('SELECT COUNT(*) as count FROM investigation_attempts').fetchone()
        total_attempts = total_attempts_row['count'] if total_attempts_row else 0

        # Fetch all bkt_state entries
        rows = conn.execute('''
            SELECT player_id, skill, p_known, observations, correct_count
            FROM bkt_state
        ''').fetchall()

        # Group by skill
        skill_data = {skill: {'p_values': [], 'sufficient_count': 0, 'insufficient_count': 0} for skill in SKILLS}

        players_seen_per_skill = {skill: set() for skill in SKILLS}

        for r in rows:
            skill = r['skill']
            if skill in skill_data:
                players_seen_per_skill[skill].add(r['player_id'])
                obs = r['observations']
                if obs >= 2:
                    skill_data[skill]['p_values'].append(r['p_known'] * 100)
                    skill_data[skill]['sufficient_count'] += 1
                else:
                    skill_data[skill]['insufficient_count'] += 1

        # Account for players who have no record for a skill at all as insufficient
        for skill in SKILLS:
            missing_count = total_players - len(players_seen_per_skill[skill])
            skill_data[skill]['insufficient_count'] += max(0, missing_count)

        skills_summary = {}
        for skill in SKILLS:
            p_vals = skill_data[skill]['p_values']
            avg_mastery = round(sum(p_vals) / len(p_vals), 1) if p_vals else None
            skills_summary[skill] = {
                'average_mastery_percent': avg_mastery,
                'sufficient_participants': skill_data[skill]['sufficient_count'],
                'insufficient_participants': skill_data[skill]['insufficient_count'],
                'sample_size': len(p_vals),
                'min_mastery': round(min(p_vals), 1) if p_vals else None,
                'max_mastery': round(max(p_vals), 1) if p_vals else None,
            }

        # Participant breakdown list
        participants_rows = conn.execute('''
            SELECT p.player_id, p.display_name, p.email, p.created_at, p.last_active,
                   COUNT(DISTINCT c.case_id) as cases_completed,
                   COUNT(a.attempt_id) as attempts_count,
                   AVG(a.game_score) as avg_game_score
            FROM players p
            LEFT JOIN case_completions c ON p.player_id = c.player_id AND c.bkt_updated = 1
            LEFT JOIN investigation_attempts a ON p.player_id = a.player_id
            GROUP BY p.player_id
            ORDER BY p.last_active DESC
        ''').fetchall()

        participants_list = []
        for pr in participants_rows:
            pid = pr['player_id']
            # Fetch skills for this player
            player_skills = conn.execute('''
                SELECT skill, p_known, observations, correct_count
                FROM bkt_state WHERE player_id = ?
            ''', (pid,)).fetchall()

            skills_map = {}
            weak_skills = []
            has_any_sufficient = False

            for ps in player_skills:
                sk = ps['skill']
                obs = ps['observations']
                pk = round(ps['p_known'] * 100, 1)
                is_suff = obs >= 2
                if is_suff:
                    has_any_sufficient = True
                    if pk < 50.0:
                        weak_skills.append(sk)
                skills_map[sk] = {
                    'p_known_percent': pk,
                    'observations': obs,
                    'is_sufficient': is_suff
                }

            participants_list.append({
                'player_id': pid,
                'display_name': pr['display_name'] or f"Detektif-{pid[:6]}",
                'email': pr['email'] or "-",
                'cases_completed': pr['cases_completed'] or 0,
                'attempts_count': pr['attempts_count'] or 0,
                'avg_game_score': round(pr['avg_game_score'], 1) if pr['avg_game_score'] is not None else 0.0,
                'skills': skills_map,
                'weak_skills': weak_skills,
                'has_sufficient_data': has_any_sufficient
            })

        return {
            'total_players': total_players,
            'total_attempts': total_attempts,
            'skills_summary': skills_summary,
            'participants': participants_list
        }


# Initialize database on module import
init_database()
