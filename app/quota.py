"""Atomic daily provider-attempt budget shared by local workers."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

class DailyQuota:
    def __init__(self, path: str, limit: int):
        self.path = path
        self.limit = limit
        with closing(sqlite3.connect(path, timeout=2)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS quota (day TEXT PRIMARY KEY, used INTEGER NOT NULL)")

    def reserve(self, attempts: int) -> bool:
        # Reserve worst-case attempts; never refund possibly billed failures.
        day = datetime.now(timezone.utc).date().isoformat()
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM quota WHERE day != ?", (day,))
            db.execute("INSERT OR IGNORE INTO quota VALUES (?, 0)", (day,))
            used = db.execute("SELECT used FROM quota WHERE day = ?", (day,)).fetchone()[0]
            if used + attempts > self.limit:
                return False
            db.execute("UPDATE quota SET used = used + ? WHERE day = ?", (attempts, day))
            return True
