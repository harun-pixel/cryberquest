"""
Modul Database & Manajemen Leaderboard Solo dan Multiplayer Room.

Menyediakan penyimpanan SQLite persisten untuk:
1. Ruang Turnamen / Kompetisi (Room Code, Kapasitas 50/100/150/Kustom, Host).
2. Peserta Room (Skor, Kasus Selesai, Waktu, Peringkat).
3. Papan Peringkat Solo (Global).

Thread-safe dengan transaksi otomatis.
"""
import os
import sqlite3
import random
import string
from datetime import datetime
from contextlib import contextmanager
from typing import Optional, Dict, List, Any

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "leaderboard.db")


def ensure_data_dir():
    """Pastikan direktori data tersedia."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


@contextmanager
def get_db_connection():
    """Context manager untuk koneksi SQLite dengan row factory dan foreign keys."""
    ensure_data_dir()
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_leaderboard_db():
    """Inisialisasi skema tabel leaderboard dan multiplayer room."""
    ensure_data_dir()
    with get_db_connection() as conn:
        conn.executescript("""
            -- Tabel Ruang Kompetisi Multiplayer
            CREATE TABLE IF NOT EXISTS rooms (
                room_code TEXT PRIMARY KEY,
                room_name TEXT NOT NULL,
                host_player_id TEXT NOT NULL,
                host_name TEXT NOT NULL,
                max_participants INTEGER NOT NULL DEFAULT 100,
                created_at TEXT NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1
            );

            -- Tabel Peserta Ruangan & Skor Turnamen
            CREATE TABLE IF NOT EXISTS room_participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_code TEXT NOT NULL,
                player_id TEXT NOT NULL,
                player_name TEXT NOT NULL,
                score INTEGER NOT NULL DEFAULT 0,
                completed_cases_count INTEGER NOT NULL DEFAULT 0,
                total_time_seconds INTEGER NOT NULL DEFAULT 0,
                joined_at TEXT NOT NULL,
                last_active_at TEXT NOT NULL,
                UNIQUE(room_code, player_id),
                FOREIGN KEY (room_code) REFERENCES rooms(room_code) ON DELETE CASCADE
            );

            -- Tabel Pemain Solo (Global Leaderboard)
            CREATE TABLE IF NOT EXISTS solo_leaderboard (
                player_id TEXT PRIMARY KEY,
                player_name TEXT NOT NULL,
                score INTEGER NOT NULL DEFAULT 0,
                completed_cases_count INTEGER NOT NULL DEFAULT 0,
                total_time_seconds INTEGER NOT NULL DEFAULT 0,
                last_active_at TEXT NOT NULL
            );

            -- Indeks Performa
            CREATE INDEX IF NOT EXISTS idx_room_participants_score 
                ON room_participants(room_code, score DESC, completed_cases_count DESC, total_time_seconds ASC);
            CREATE INDEX IF NOT EXISTS idx_solo_score 
                ON solo_leaderboard(score DESC, completed_cases_count DESC, total_time_seconds ASC);
            CREATE INDEX IF NOT EXISTS idx_rooms_active 
                ON rooms(is_active, created_at DESC);
        """)


def _generate_room_code(length: int = 4) -> str:
    """Generate kode room unik berupa CQ-XXXX (huruf kapital dan angka)."""
    chars = string.ascii_uppercase + string.digits
    # Hapus karakter ambigu seperti O, 0, I, 1 agar mudah diketik siswa
    safe_chars = [c for c in chars if c not in ("O", "0", "I", "1")]
    suffix = "".join(random.choices(safe_chars, k=length))
    return f"CQ-{suffix}"


def create_room(room_name: str, host_player_id: str, host_name: str = "Host", max_participants: int = 100) -> Dict[str, Any]:
    """
    Membuat ruang kompetisi baru dengan batas kuota peserta.
    
    Kapasitas yang didukung: 50, 100, 150, atau kustom angka positif (1 s/d 1000).
    """
    init_leaderboard_db()
    name = (room_name or "").strip() or "Ruang Kompetisi Siber"
    h_name = (host_name or "").strip() or "Host"
    try:
        max_p = int(max_participants)
        if max_p <= 0:
            max_p = 100
        max_p = min(1000, max_p)
    except (ValueError, TypeError):
        max_p = 100

    now = datetime.now().isoformat()

    with get_db_connection() as conn:
        for _ in range(10):
            code = _generate_room_code()
            exists = conn.execute("SELECT 1 FROM rooms WHERE room_code = ?", (code,)).fetchone()
            if not exists:
                conn.execute("""
                    INSERT INTO rooms (room_code, room_name, host_player_id, host_name, max_participants, created_at, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                """, (code, name, host_player_id, h_name, max_p, now))

                # Otomatis daftarkan host sebagai peserta pertama
                conn.execute("""
                    INSERT INTO room_participants (room_code, player_id, player_name, score, completed_cases_count, joined_at, last_active_at)
                    VALUES (?, ?, ?, 0, 0, ?, ?)
                """, (code, host_player_id, h_name, now, now))

                return {
                    "success": True,
                    "room_code": code,
                    "room_name": name,
                    "host_name": h_name,
                    "max_participants": max_p,
                    "created_at": now,
                }

    raise RuntimeError("Gagal menghasilkan kode room unik setelah beberapa percobaan.")


def get_room(room_code: str) -> Optional[Dict[str, Any]]:
    """Mengambil informasi detail room berdasarkan kodenya."""
    init_leaderboard_db()
    code = (room_code or "").strip().upper()
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM rooms WHERE room_code = ?", (code,)).fetchone()
        if not row:
            return None
        
        # Hitung jumlah peserta terdaftar saat ini
        p_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM room_participants WHERE room_code = ?", (code,)
        ).fetchone()["cnt"]

        return {
            "room_code": row["room_code"],
            "room_name": row["room_name"],
            "host_player_id": row["host_player_id"],
            "host_name": row["host_name"],
            "max_participants": row["max_participants"],
            "participant_count": p_count,
            "is_full": p_count >= row["max_participants"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
        }


def join_room(room_code: str, player_id: str, player_name: str) -> Dict[str, Any]:
    """
    Mendaftarkan pemain ke ruang kompetisi.
    Memeriksa ketersediaan room dan kapasitas kuota.
    """
    init_leaderboard_db()
    code = (room_code or "").strip().upper()
    p_name = (player_name or "").strip() or "Detektif Siber"
    now = datetime.now().isoformat()

    with get_db_connection() as conn:
        room = conn.execute("SELECT * FROM rooms WHERE room_code = ?", (code,)).fetchone()
        if not room:
            return {"success": False, "error": f"Kode room '{code}' tidak ditemukan."}

        if not room["is_active"]:
            return {"success": False, "error": f"Ruang kompetisi '{code}' sudah ditutup."}

        # Cek apakah pemain sudah pernah terdaftar di room ini
        existing = conn.execute(
            "SELECT * FROM room_participants WHERE room_code = ? AND player_id = ?",
            (code, player_id)
        ).fetchone()

        if existing:
            # Perbarui nama jika berubah dan waktu aktif
            conn.execute("""
                UPDATE room_participants 
                SET player_name = ?, last_active_at = ?
                WHERE room_code = ? AND player_id = ?
            """, (p_name, now, code, player_id))
            return {
                "success": True,
                "room_code": code,
                "room_name": room["room_name"],
                "player_name": p_name,
                "message": "Berhasil kembali ke ruang kompetisi."
            }

        # Cek kapasitas
        p_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM room_participants WHERE room_code = ?", (code,)
        ).fetchone()["cnt"]

        if p_count >= room["max_participants"]:
            return {
                "success": False,
                "error": f"Maaf, ruang kompetisi ini sudah penuh (Kapasitas: {room['max_participants']} peserta)."
            }

        # Daftarkan peserta baru
        conn.execute("""
            INSERT INTO room_participants (room_code, player_id, player_name, score, completed_cases_count, joined_at, last_active_at)
            VALUES (?, ?, ?, 0, 0, ?, ?)
        """, (code, player_id, p_name, now, now))

        return {
            "success": True,
            "room_code": code,
            "room_name": room["room_name"],
            "player_name": p_name,
            "message": "Berhasil bergabung ke ruang kompetisi!"
        }


def update_room_participant_score(
    room_code: str,
    player_id: str,
    player_name: str,
    score: int,
    completed_count: int,
    elapsed_seconds: int = 0
):
    """Memperbarui skor peserta dalam room saat menyelesaikan kasus investigasi."""
    init_leaderboard_db()
    code = (room_code or "").strip().upper()
    now = datetime.now().isoformat()

    with get_db_connection() as conn:
        existing = conn.execute(
            "SELECT score, completed_cases_count, total_time_seconds FROM room_participants WHERE room_code = ? AND player_id = ?",
            (code, player_id)
        ).fetchone()

        if existing:
            new_score = max(existing["score"], score)
            new_completed = max(existing["completed_cases_count"], completed_count)
            new_time = existing["total_time_seconds"] + max(0, elapsed_seconds)
            conn.execute("""
                UPDATE room_participants 
                SET score = ?, completed_cases_count = ?, total_time_seconds = ?, player_name = ?, last_active_at = ?
                WHERE room_code = ? AND player_id = ?
            """, (new_score, new_completed, new_time, player_name, now, code, player_id))
        else:
            # Auto-join jika belum terdaftar
            conn.execute("""
                INSERT INTO room_participants (room_code, player_id, player_name, score, completed_cases_count, total_time_seconds, joined_at, last_active_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (code, player_id, player_name, score, completed_count, elapsed_seconds, now, now))


def get_room_leaderboard(room_code: str) -> Dict[str, Any]:
    """Mengambil papan peringkat real-time khusus peserta di suatu room."""
    init_leaderboard_db()
    code = (room_code or "").strip().upper()
    with get_db_connection() as conn:
        room = conn.execute("SELECT * FROM rooms WHERE room_code = ?", (code,)).fetchone()
        if not room:
            return {"error": "Room tidak ditemukan", "participants": []}

        rows = conn.execute("""
            SELECT player_id, player_name, score, completed_cases_count, total_time_seconds, joined_at, last_active_at
            FROM room_participants
            WHERE room_code = ?
            ORDER BY score DESC, completed_cases_count DESC, total_time_seconds ASC, joined_at ASC
        """, (code,)).fetchall()

        participants = []
        for rank, r in enumerate(rows, start=1):
            participants.append({
                "rank": rank,
                "player_id": r["player_id"],
                "player_name": r["player_name"],
                "score": r["score"],
                "completed_cases_count": r["completed_cases_count"],
                "total_time_seconds": r["total_time_seconds"],
                "joined_at": r["joined_at"],
                "last_active_at": r["last_active_at"]
            })

        return {
            "room_code": room["room_code"],
            "room_name": room["room_name"],
            "host_name": room["host_name"],
            "max_participants": room["max_participants"],
            "total_participants": len(participants),
            "is_active": bool(room["is_active"]),
            "created_at": room["created_at"],
            "participants": participants,
        }


def update_solo_leaderboard(player_id: str, player_name: str, score: int, completed_count: int, elapsed_seconds: int = 0):
    """Memperbarui skor pemain solo di papan peringkat global."""
    init_leaderboard_db()
    now = datetime.now().isoformat()
    p_name = (player_name or "").strip() or "Detektif Siber"

    with get_db_connection() as conn:
        existing = conn.execute("SELECT score, completed_cases_count, total_time_seconds FROM solo_leaderboard WHERE player_id = ?", (player_id,)).fetchone()
        if existing:
            new_score = max(existing["score"], score)
            new_completed = max(existing["completed_cases_count"], completed_count)
            new_time = existing["total_time_seconds"] + max(0, elapsed_seconds)
            conn.execute("""
                UPDATE solo_leaderboard
                SET score = ?, completed_cases_count = ?, total_time_seconds = ?, player_name = ?, last_active_at = ?
                WHERE player_id = ?
            """, (new_score, new_completed, new_time, p_name, now, player_id))
        else:
            conn.execute("""
                INSERT INTO solo_leaderboard (player_id, player_name, score, completed_cases_count, total_time_seconds, last_active_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (player_id, p_name, score, completed_count, elapsed_seconds, now))


def get_solo_leaderboard(limit: int = 50) -> List[Dict[str, Any]]:
    """Mengambil daftar peringkat pemain solo tertinggi (Global)."""
    init_leaderboard_db()
    with get_db_connection() as conn:
        rows = conn.execute("""
            SELECT player_id, player_name, score, completed_cases_count, total_time_seconds, last_active_at
            FROM solo_leaderboard
            ORDER BY score DESC, completed_cases_count DESC, total_time_seconds ASC
            LIMIT ?
        """, (limit,)).fetchall()

        results = []
        for rank, r in enumerate(rows, start=1):
            results.append({
                "rank": rank,
                "player_id": r["player_id"],
                "player_name": r["player_name"],
                "score": r["score"],
                "completed_cases_count": r["completed_cases_count"],
                "total_time_seconds": r["total_time_seconds"],
                "last_active_at": r["last_active_at"],
            })
        return results


def get_all_active_rooms(limit: int = 20) -> List[Dict[str, Any]]:
    """Mengambil daftar ruang kompetisi yang sedang aktif."""
    init_leaderboard_db()
    with get_db_connection() as conn:
        rows = conn.execute("""
            SELECT r.room_code, r.room_name, r.host_name, r.max_participants, r.created_at,
                   COUNT(p.id) AS participant_count
            FROM rooms r
            LEFT JOIN room_participants p ON r.room_code = p.room_code
            WHERE r.is_active = 1
            GROUP BY r.room_code
            ORDER BY r.created_at DESC
            LIMIT ?
        """, (limit,)).fetchall()

        results = []
        for r in rows:
            results.append({
                "room_code": r["room_code"],
                "room_name": r["room_name"],
                "host_name": r["host_name"],
                "max_participants": r["max_participants"],
                "participant_count": r["participant_count"],
                "is_full": r["participant_count"] >= r["max_participants"],
                "created_at": r["created_at"],
            })
        return results


def clear_solo_leaderboard() -> None:
    """Membersihkan seluruh catatan leaderboard solo lama saat user baru mulai."""
    init_leaderboard_db()
    with get_db_connection() as conn:
        conn.execute("DELETE FROM solo_leaderboard")


def reset_all_leaderboard_data() -> None:
    """Membersihkan seluruh catatan leaderboard solo dan room lama."""
    init_leaderboard_db()
    with get_db_connection() as conn:
        conn.execute("DELETE FROM room_participants")
        conn.execute("DELETE FROM rooms")
        conn.execute("DELETE FROM solo_leaderboard")


# Inisialisasi saat import
try:
    init_leaderboard_db()
except Exception as _e:
    print(f"[Leaderboard] Gagal inisialisasi database: {_e}")

