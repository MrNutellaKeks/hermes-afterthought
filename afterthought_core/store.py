"""Everything the plugin remembers: threads, notes, rules, runs. One SQLite file in plugin-data."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  due_at REAL, check_at REAL, state TEXT NOT NULL DEFAULT 'open', outcome TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL, updated REAL NOT NULL, watch TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, text TEXT NOT NULL, why_now TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL DEFAULT '', thread_id INTEGER, run_id INTEGER,
  state TEXT NOT NULL, held_reason TEXT NOT NULL DEFAULT '', created REAL NOT NULL, expires_at REAL,
  sent_at REAL, verdict TEXT NOT NULL DEFAULT '', verdict_reason TEXT NOT NULL DEFAULT '', verdict_at REAL,
  asked INTEGER NOT NULL DEFAULT 0, draft_id INTEGER, not_on TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, mode TEXT NOT NULL, execution TEXT NOT NULL DEFAULT '', started REAL NOT NULL, finished REAL,
  summary TEXT NOT NULL DEFAULT '', considered TEXT NOT NULL DEFAULT '[]', seen TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS evidence (
  run_id INTEGER NOT NULL, ref TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', PRIMARY KEY (run_id, ref));
CREATE TABLE IF NOT EXISTS points (
  id INTEGER PRIMARY KEY, ref TEXT NOT NULL, text TEXT NOT NULL, asked INTEGER NOT NULL DEFAULT 0,
  outcome TEXT NOT NULL DEFAULT '', thread_id INTEGER, reason TEXT NOT NULL DEFAULT '', run_id INTEGER,
  created REAL NOT NULL, decided REAL);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, on_yes TEXT NOT NULL, file TEXT NOT NULL DEFAULT '', run_id INTEGER NOT NULL,
  strange INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, days TEXT NOT NULL DEFAULT '[]', said TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS chats (session_id TEXT PRIMARY KEY, last_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

VERDICTS = ("used", "known", "outdated", "no", "stop", "later")
ADDED = (  # columns that came after a table was first released
    ("evidence", "text", "TEXT NOT NULL DEFAULT ''"), ("threads", "watch", "TEXT NOT NULL DEFAULT ''"),
    ("notes", "asked", "INTEGER NOT NULL DEFAULT 0"), ("notes", "draft_id", "INTEGER"), ("notes", "not_on", "TEXT NOT NULL DEFAULT ''"),
)
EVIDENCE_CHARS = 60_000
SEARCHES = "~searches"  # search results: a note may agree with them, but not name them as its source


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        with closing(self._open()) as db, db:
            db.executescript(SCHEMA)
            for table, column, kind in ADDED:
                if column not in {c["name"] for c in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def rows(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        with closing(self._open()) as db:
            return [dict(r) for r in db.execute(sql, args)]

    def one(self, sql: str, *args: Any) -> dict[str, Any] | None:
        found = self.rows(sql, *args)
        return found[0] if found else None

    def write(self, sql: str, *args: Any) -> int:
        """Run one statement; the new row id for an INSERT, else the number of changed rows."""
        with closing(self._open()) as db, db:
            cur = db.execute(sql, args)
            return int(cur.lastrowid or 0) if sql.lstrip().upper().startswith("INSERT") else cur.rowcount

    # -- meta ---------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM meta WHERE key=?", key)
        return default if row is None else json.loads(row["value"])

    def set(self, key: str, value: Any) -> None:
        self.write("INSERT OR REPLACE INTO meta VALUES (?,?)", key, json.dumps(value, ensure_ascii=False))

    # -- runs ---------------------------------------------------------------

    def start_run(self, mode: str, seen: dict[str, int], now: float | None = None, execution: str = "") -> int:
        return self.write(
            "INSERT INTO runs (mode, execution, started, seen) VALUES (?,?,?,?)",
            mode, execution, now or time.time(), json.dumps(seen),
        )

    def open_run(self, execution: str) -> dict[str, Any] | None:
        """The unfinished run of one cron execution. Two runs at once must not share their sources."""
        return self.one("SELECT * FROM runs WHERE finished IS NULL AND execution=? ORDER BY id DESC LIMIT 1", execution)

    def finish_run(self, run_id: int, summary: str, considered: list[str], now: float | None = None) -> None:
        run = self.one("SELECT * FROM runs WHERE id=?", run_id)
        if run is None:
            return
        self.write(
            "UPDATE runs SET finished=?, summary=?, considered=? WHERE id=?",
            now or time.time(), summary, json.dumps(considered, ensure_ascii=False), run_id,
        )
        self.mark_seen(json.loads(run["seen"]))
        # What was read is only needed until the notes are checked. Runs that died are cleared a day later.
        self.write(
            "UPDATE evidence SET text='' WHERE run_id=? OR run_id IN (SELECT id FROM runs WHERE started<?)",
            run_id, (now or time.time()) - 86400,
        )

    def mark_seen(self, seen: dict[str, int]) -> None:
        for session_id, last_id in seen.items():
            self.write(
                "INSERT INTO chats VALUES (?,?) ON CONFLICT(session_id) DO UPDATE SET last_id=MAX(last_id, excluded.last_id)",
                session_id, last_id,
            )

    def seen(self) -> dict[str, int]:
        return {r["session_id"]: r["last_id"] for r in self.rows("SELECT * FROM chats")}

    def add_evidence(self, run_id: int, read: dict[str, str]) -> None:
        """What a run has read, by ref. Reading more of the same source adds to its text."""
        for ref, text in read.items():
            self.write(
                """INSERT INTO evidence (run_id, ref, text) VALUES (?,?,?) ON CONFLICT(run_id, ref) DO UPDATE
                   SET text=CASE WHEN instr(text, excluded.text) THEN text ELSE substr(text||char(10)||excluded.text, 1, ?) END""",
                run_id, ref, text[:EVIDENCE_CHARS], EVIDENCE_CHARS,
            )

    def evidence(self, run_id: int) -> set[str]:
        return {r["ref"] for r in self.rows("SELECT ref FROM evidence WHERE run_id=? AND ref<>?", run_id, SEARCHES)}

    def evidence_text(self, run_id: int, ref: str) -> str:
        row = self.one("SELECT text FROM evidence WHERE run_id=? AND ref=?", run_id, ref)
        return row["text"] if row else ""

    def other_texts(self, run_id: int, ref: str) -> list[str]:
        return [r["text"] for r in self.rows("SELECT text FROM evidence WHERE run_id=? AND ref<>? AND text<>''", run_id, ref)]

    # -- threads ------------------------------------------------------------

    def open_threads(self) -> list[dict[str, Any]]:
        return self.rows("SELECT * FROM threads WHERE state='open' ORDER BY COALESCE(check_at, due_at, updated)")

    def due_threads(self, now: float) -> list[dict[str, Any]]:
        """Threads to look at now. One without a time to check comes up after a week, one with a due date also the day before."""
        return self.rows(
            """SELECT * FROM threads WHERE state='open' AND (COALESCE(check_at, due_at, updated+604800)<=?
               OR (due_at-86400<=? AND updated<due_at-86400)) ORDER BY COALESCE(check_at, due_at, updated)""",
            now, now,
        )

    # -- open points, see points.py -------------------------------------------

    def open_points(self) -> list[dict[str, Any]]:
        return self.rows("SELECT * FROM points WHERE outcome='' ORDER BY id")

    def ask_points(self, new: list[tuple[str, str]], tries: int, now: float) -> list[dict[str, Any]]:
        """Add today's points, give up on those that enough runs have ignored, and return all a run has to answer."""
        self.write(
            "UPDATE points SET outcome='dropped', reason=?, decided=? WHERE outcome='' AND asked>=?",
            f"{tries} runs ended without a word about it", now, tries,
        )
        for ref, text in new:
            self.add_point(ref, text, now)
        self.write("UPDATE points SET asked=asked+1 WHERE outcome=''")
        return self.open_points()

    def add_point(self, ref: str, text: str, now: float) -> int:
        same = self.one("SELECT id FROM points WHERE outcome='' AND ref=? AND text=?", ref, text)
        return same["id"] if same else self.write("INSERT INTO points (ref, text, created) VALUES (?,?,?)", ref, text, now)

    def decided_points(self, since: float, limit: int = 15) -> list[dict[str, Any]]:
        return self.rows("SELECT * FROM points WHERE outcome<>'' AND decided>=? ORDER BY decided DESC, id LIMIT ?", since, limit)

    # -- notes --------------------------------------------------------------

    def notes(self, since: float, states: tuple[str, ...] = ("queued", "sent")) -> list[dict[str, Any]]:
        marks = ",".join("?" * len(states))
        return self.rows(f"SELECT * FROM notes WHERE created>=? AND state IN ({marks}) ORDER BY id", since, *states)

    def record_verdict(self, number: int, verdict: str, reason: str, now: float | None = None) -> bool:
        return bool(
            self.write(
                "UPDATE notes SET verdict=?, verdict_reason=?, verdict_at=? WHERE id=? AND state='sent'",
                verdict, reason, now or time.time(), number,
            )
        )
