"""Remembers what each chat has already been sent, so every call brings only new items."""
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from .models import TITLE_KEY, NewsItem

KEEP = timedelta(days=30)
# Weekly columns reuse their title, so a title only counts as a repeat for a few days.
KEEP_TITLES = timedelta(hours=72)


class SentStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sent (chat_id INTEGER NOT NULL, key TEXT NOT NULL, "
                       "sent_at TEXT NOT NULL, PRIMARY KEY (chat_id, key)) WITHOUT ROWID")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    def sent_keys(self, chat_id: int, now: datetime) -> frozenset[str]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT key FROM sent WHERE chat_id = ? AND (key NOT LIKE ? OR sent_at >= ?)",
                              (chat_id, f"{TITLE_KEY}%", (now - KEEP_TITLES).isoformat()))
            return frozenset(row[0] for row in rows)

    def mark_sent(self, chat_id: int, items: Iterable[NewsItem], now: datetime) -> None:
        rows = [(chat_id, key, now.isoformat()) for item in items for key in item.keys]
        with closing(self._connect()) as db, db:
            db.executemany("INSERT OR REPLACE INTO sent VALUES (?, ?, ?)", rows)
            db.execute("DELETE FROM sent WHERE sent_at < ?", ((now - KEEP).isoformat(),))
