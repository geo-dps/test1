import sqlite3
import asyncio
from pathlib import Path
from typing import Optional

DB_PATH = Path("streak.db")

class Database:
    def __init__(self, path: Path = DB_PATH):
        self.path = path
        self._lock = asyncio.Lock()

    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    async def init(self):
        async with self._lock:
            conn = self._connect()
            try:
                conn.executescript("""
                CREATE TABLE IF NOT EXISTS daily_activity (
                    day TEXT PRIMARY KEY,
                    user_a INTEGER NOT NULL DEFAULT 0,
                    user_b INTEGER NOT NULL DEFAULT 0,
                    counted INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """)
                conn.commit()
            finally:
                conn.close()

    async def mark_user(self, day: str, user: str) -> bool:
        """Mark A/B for a day. Returns True if the day became counted."""
        async with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO daily_activity(day) VALUES (?)",
                    (day,),
                )
                if user == "a":
                    conn.execute(
                        "UPDATE daily_activity SET user_a=1 WHERE day=?",
                        (day,),
                    )
                elif user == "b":
                    conn.execute(
                        "UPDATE daily_activity SET user_b=1 WHERE day=?",
                        (day,),
                    )
                else:
                    raise ValueError("user must be 'a' or 'b'")

                row = conn.execute(
                    "SELECT user_a, user_b, counted FROM daily_activity WHERE day=?",
                    (day,),
                ).fetchone()

                became_counted = bool(row["user_a"] and row["user_b"] and not row["counted"])
                if became_counted:
                    conn.execute(
                        "UPDATE daily_activity SET counted=1 WHERE day=?",
                        (day,),
                    )
                conn.commit()
                return became_counted
            finally:
                conn.close()

    async def get_day(self, day: str) -> Optional[sqlite3.Row]:
        async with self._lock:
            conn = self._connect()
            try:
                return conn.execute(
                    "SELECT * FROM daily_activity WHERE day=?", (day,)
                ).fetchone()
            finally:
                conn.close()

    async def get_state(self, key: str, default=None):
        async with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT value FROM state WHERE key=?", (key,)
                ).fetchone()
                return row["value"] if row else default
            finally:
                conn.close()

    async def set_state(self, key: str, value):
        async with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO state(key,value) VALUES (?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, str(value)),
                )
                conn.commit()
            finally:
                conn.close()

    async def reset(self):
        async with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM daily_activity")
                conn.execute("DELETE FROM state")
                conn.commit()
            finally:
                conn.close()
