"""Historie dauerhaft speichern: SQLite-Datei im Datenordner des Benutzers."""

import os
import sqlite3
import time

from PyQt6.QtCore import QStandardPaths

from . import constants as c

_COLUMNS = "time, value, text, name, object_id, ccu, kind"     # Reihenfolge wie HistoryModel
_SECONDS_PER_DAY = 86400


def history_path():
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return os.path.join(base, c.APP_NAME, c.HISTORY_FILE)


class HistoryStore:
    """Alle Methoden können sqlite3.Error oder OSError werfen."""

    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._db = sqlite3.connect(path, timeout=c.HISTORY_LOCK_TIMEOUT_S)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS history (nr INTEGER PRIMARY KEY, saved INTEGER NOT NULL, "
                "time TEXT, value TEXT, text TEXT, name TEXT, object_id TEXT, ccu TEXT, kind TEXT)")
            self._db.execute("CREATE INDEX IF NOT EXISTS history_saved ON history (saved)")

    def append(self, rows):
        saved = int(time.time())
        with self._db:
            self._db.executemany(
                f"INSERT INTO history (saved, {_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(saved, *row) for row in rows])

    def load(self, limit):
        """Die neuesten Einträge, der älteste davon zuerst."""
        rows = self._db.execute(
            f"SELECT {_COLUMNS} FROM history ORDER BY nr DESC LIMIT ?", (limit,)).fetchall()
        return rows[::-1]

    def prune(self):
        """Löscht Einträge, deren Aufzeichnung zu lange her ist."""
        with self._db:
            self._db.execute("DELETE FROM history WHERE saved < ?",
                             (int(time.time()) - c.HISTORY_KEEP_DAYS * _SECONDS_PER_DAY,))

    def rename_ccu(self, old, new):
        with self._db:
            self._db.execute("UPDATE history SET ccu = ? WHERE ccu = ?", (new, old))

    def clear(self):
        with self._db:
            self._db.execute("DELETE FROM history")
        self._db.execute("VACUUM")

    def close(self):
        self._db.close()
