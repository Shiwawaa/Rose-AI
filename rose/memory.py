"""What Rose keeps between restarts: facts you asked her to remember, and session notes."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

_SECRET = re.compile(r"pass(word|code|phrase)|\bpin\b|api.?key|secret|\btoken\b|private key|"
                     r"(?=[\w\-.]*\d)[\w\-.]{24,}|\b(\d[ -]?){13,19}\b", re.I)
_FILLER = {"a", "an", "the", "my", "about", "that", "this", "it", "is", "of", "on", "to", "i"}


def looks_secret(text: str) -> bool:
    return bool(_SECRET.search(text))


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower())) - _FILLER


class Memory:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _db(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.executescript("CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, text TEXT UNIQUE, t REAL);"
                         "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, project TEXT, text TEXT, t REAL);"
                         "CREATE TABLE IF NOT EXISTS current (id INTEGER PRIMARY KEY CHECK (id = 1), project TEXT);")
        return db

    def _query(self, sql: str, *args) -> list[tuple]:
        with closing(self._db()) as db, db:
            return db.execute(sql, args).fetchall()

    def add(self, text: str) -> None:
        self._query("INSERT OR REPLACE INTO facts (text, t) VALUES (?, ?)", " ".join(text.split()), time.time())

    def facts(self, query: str = "") -> list[str]:
        """All facts, oldest first; with a query, those containing all its meaningful words."""
        rows = [r[0] for r in self._query("SELECT text FROM facts ORDER BY t, id")]
        if not query:
            return rows
        want = _words(query)
        return [f for f in rows if want and want <= _words(f)]

    def delete(self, facts: list[str]) -> None:
        for f in facts:
            self._query("DELETE FROM facts WHERE text = ?", f)

    def add_note(self, project: str, text: str) -> None:
        self._query("INSERT INTO notes (project, text, t) VALUES (?, ?, ?)", project, text, time.time())

    def last_note(self, project: str = "") -> tuple[str, str, float] | None:
        rows = self._query("SELECT project, text, t FROM notes WHERE ? IN ('', project) ORDER BY id DESC LIMIT 1", project)
        return rows[0] if rows else None

    def set_project(self, project: str) -> None:
        self._query("INSERT OR REPLACE INTO current (id, project) VALUES (1, ?)", project)

    def project(self) -> str:
        """The project last started, kept across restarts."""
        rows = self._query("SELECT project FROM current")
        return rows[0][0] if rows else ""
