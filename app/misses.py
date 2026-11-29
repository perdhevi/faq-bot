"""Logs unanswered questions to SQLite so you can turn them into new FAQ entries.

Visitors may type personal data (emails, phone numbers, names), so the log is bounded:
rows older than `retention_days` are deleted, and at most `max_rows` are kept.
"""
import sqlite3
import threading
from pathlib import Path


class MissLog:
    def __init__(self, path: str | Path, max_rows: int = 10_000, retention_days: int = 90):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.max_rows, self.retention_days = max_rows, retention_days
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS misses (
                id INTEGER PRIMARY KEY,
                ts TEXT DEFAULT (datetime('now')),
                channel TEXT, question TEXT, best_score REAL)"""
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS misses_ts ON misses (ts)")
        with self._lock:
            self._prune()
            self._db.commit()

    def add(self, channel: str, question: str, best_score: float) -> None:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO misses (channel, question, best_score) VALUES (?, ?, ?)",
                (channel, question[:500], best_score),
            )
            if cur.lastrowid % 100 == 0:  # cheap enough to do every 100 inserts
                self._prune()
            self._db.commit()

    def _prune(self) -> None:
        if self.retention_days > 0:
            self._db.execute("DELETE FROM misses WHERE ts < datetime('now', ?)", (f"-{self.retention_days} days",))
        if self.max_rows > 0:
            self._db.execute(
                "DELETE FROM misses WHERE id <= (SELECT MAX(id) FROM misses) - ?", (self.max_rows,))

    def recent(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT ts, channel, question, best_score FROM misses ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(zip(("ts", "channel", "question", "best_score"), r)) for r in rows]
