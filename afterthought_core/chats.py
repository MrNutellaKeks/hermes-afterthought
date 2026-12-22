"""Read finished conversations from the Hermes session store, read-only."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

# Rows Hermes writes into a chat itself: they carry the user role but nobody typed them.
SYNTHETIC = ("[IMPORTANT:", "[Cron delivery:", "[SYSTEM", "You've reached the maximum number of tool-calling")
MESSAGE_CHARS = 700
CHAT_CHARS = 6000
FIRST_LOOK_DAYS = 7


@dataclass
class Chat:
    session_id: str
    title: str
    source: str
    last_id: int
    last_at: float
    lines: list[tuple[str, float, str]]  # (role, time, text)

    def excerpt(self) -> str:
        """The newest lines that fit, oldest first."""
        kept: list[str] = []
        size = 0
        for role, _, text in reversed(self.lines):
            line = f"{role}: {text}"
            if kept and size + len(line) > CHAT_CHARS:
                kept.append("(earlier messages left out)")
                break
            kept.append(line)
            size += len(line)
        return "\n".join(reversed(kept))


def _open(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def _text(content: str) -> str:
    """A message's words. Messages with attachments are stored as a JSON list of parts."""
    if content.startswith("["):
        try:
            parts = json.loads(content)
        except ValueError:
            return content
        if isinstance(parts, list) and all(isinstance(p, dict) for p in parts):
            return " ".join(str(p.get("text") or "") for p in parts).strip()
    return content


def _typed(row: sqlite3.Row) -> bool:
    return row["display_kind"] is None and not row["content"].startswith(SYNTHETIC)


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MESSAGE_CHARS else text[: MESSAGE_CHARS - 1] + "…"


def last_user_activity(path: Path, skip_sources: list[str], now: float) -> float:
    """When the user last wrote in any chat (0 when not in the last day)."""
    marks = ",".join("?" * len(skip_sources)) or "''"
    with closing(_open(path)) as db:
        for row in db.execute(
            f"""SELECT m.timestamp, m.content, m.display_kind FROM messages m JOIN sessions s ON s.id=m.session_id
                WHERE m.role='user' AND m.timestamp>? AND length(m.content)>0 AND s.source NOT IN ({marks})
                ORDER BY m.timestamp DESC LIMIT 20""",
            (now - 86400, *skip_sources),
        ):
            if _typed(row):
                return float(row["timestamp"])
    return 0.0


def finished(
    path: Path, seen: dict[str, int], skip_sources: list[str], now: float, settle_minutes: int, limit: int = 6
) -> list[Chat]:
    """Chats with new words from the user that have gone quiet, most recent first."""
    marks = ",".join("?" * len(skip_sources)) or "''"
    chats: list[Chat] = []
    with closing(_open(path)) as db:
        heads = db.execute(
            f"""SELECT s.id, s.title, s.source, MAX(m.id) AS last_id, MAX(m.timestamp) AS last_at
                FROM messages m JOIN sessions s ON s.id=m.session_id
                WHERE m.timestamp>? AND s.source NOT IN ({marks}) GROUP BY s.id ORDER BY last_at DESC""",
            (now - FIRST_LOOK_DAYS * 86400, *skip_sources),
        ).fetchall()
        for head in heads:
            floor = seen.get(head["id"], 0)
            if head["last_id"] <= floor or head["last_at"] > now - settle_minutes * 60:
                continue
            rows = db.execute(
                """SELECT id, role, content, timestamp, display_kind FROM messages
                   WHERE session_id=? AND id>? AND timestamp>? AND role IN ('user','assistant') AND length(content)>0
                   ORDER BY id""",
                (head["id"], floor, now - FIRST_LOOK_DAYS * 86400),
            ).fetchall()
            lines = _turns(rows)
            if any(role == "user" for role, _, _ in lines):
                chats.append(
                    Chat(head["id"], head["title"] or "", head["source"], head["last_id"], head["last_at"], lines)
                )
            if len(chats) >= limit:
                break
    return chats


def _turns(rows: list[sqlite3.Row]) -> list[tuple[str, float, str]]:
    """What the user typed, and the assistant's last words before each of those: its answer, not its progress."""
    lines: list[tuple[str, float, str]] = []
    answer: sqlite3.Row | None = None
    for row in rows:
        if row["role"] == "assistant":
            if row["display_kind"] is None and row["content"].strip() != "[SILENT]":
                answer = row
            continue
        if not _typed(row):
            continue
        if answer is not None:
            lines.append(("assistant", answer["timestamp"], _clip(_text(answer["content"]))))
            answer = None
        lines.append(("user", row["timestamp"], _clip(_text(row["content"]))))
    if answer is not None:
        lines.append(("assistant", answer["timestamp"], _clip(_text(answer["content"]))))
    return lines


def recent_titles(path: Path, skip_sources: list[str], now: float, days: int = 14) -> list[str]:
    """What the user has been busy with lately, by chat title."""
    marks = ",".join("?" * len(skip_sources)) or "''"
    with closing(_open(path)) as db:
        rows = db.execute(
            f"""SELECT title, MAX(started_at) AS at FROM sessions
                WHERE started_at>? AND title IS NOT NULL AND title<>'' AND message_count>1 AND source NOT IN ({marks})
                GROUP BY title ORDER BY at DESC LIMIT 30""",
            (now - days * 86400, *skip_sources),
        ).fetchall()
    return [r["title"] for r in rows]


def title(path: Path, session_id: str) -> str:
    with closing(_open(path)) as db:
        row = db.execute("SELECT title FROM sessions WHERE id=?", (session_id,)).fetchone()
    return (row["title"] or "") if row else ""
