"""Read finished conversations from the Hermes session store, read-only."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .settings import Settings

# Rows Hermes writes into a chat itself: they carry the user role but nobody typed them.
SYNTHETIC = ("[IMPORTANT:", "[Cron delivery:", "[SYSTEM", "You've reached the maximum number of tool-calling")
MESSAGE_CHARS = 700
HITS, QUOTES, QUOTE_CHARS = 6, 2, 280
WORD = re.compile(r"[^\W_]{3,}")
JSON_MARK = "\x00json:"  # how Hermes stores a message made of parts


@dataclass
class Chat:
    session_id: str
    title: str
    source: str
    last_id: int
    last_at: float
    lines: list[tuple[str, float, str]]  # (role, time, text)
    profile: str = ""  # set by profiles.py

    def excerpt(self, limit: int) -> str:
        """The newest lines that fit, oldest first."""
        kept: list[str] = []
        size = 0
        for role, _, text in reversed(self.lines):
            line = f"{role}: {text}"
            if kept and size + len(line) > limit:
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
    if content.startswith(("[", JSON_MARK)):
        try:
            parts = json.loads(content.removeprefix(JSON_MARK))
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
                WHERE m.role='user' AND m.timestamp>? AND m.content<>'' AND s.source NOT IN ({marks})
                ORDER BY m.timestamp DESC LIMIT 20""",
            (now - 86400, *skip_sources),
        ):
            if _typed(row):
                return float(row["timestamp"])
    return 0.0


def finished(path: Path, seen: dict[str, int], cfg: Settings, now: float, limit: int = 0) -> list[Chat]:
    """Chats with new words from the user that have gone quiet, most recent first."""
    marks = ",".join("?" * len(cfg.skip_sources)) or "''"
    oldest = now - cfg.first_look_days * 86400
    chats: list[Chat] = []
    with closing(_open(path)) as db:
        heads = db.execute(
            f"""SELECT s.id, s.title, s.source, MAX(m.id) AS last_id, MAX(m.timestamp) AS last_at
                FROM messages m JOIN sessions s ON s.id=m.session_id
                WHERE m.timestamp>? AND s.source NOT IN ({marks}) GROUP BY s.id ORDER BY last_at DESC""",
            (oldest, *cfg.skip_sources),
        ).fetchall()
        for head in heads:
            floor = seen.get(head["id"], 0)
            if head["last_id"] <= floor or head["last_at"] > now - cfg.settle_minutes * 60:
                continue
            rows = db.execute(
                """SELECT id, role, content, timestamp, display_kind FROM messages
                   WHERE session_id=? AND id>? AND timestamp>? AND role IN ('user','assistant') AND content<>''
                   ORDER BY id""",
                (head["id"], floor, oldest),
            ).fetchall()
            lines = _turns(rows)
            if any(role == "user" for role, _, _ in lines):
                chats.append(
                    Chat(head["id"], head["title"] or "", head["source"], head["last_id"], head["last_at"], lines)
                )
            if len(chats) >= (limit or cfg.chats_per_run):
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


def _matching(
    home: Path, query: str, skip_sources: list[str], newest: bool, by_user: bool, any_word: bool = False
) -> list[int]:
    """Ids of matching messages, best first, from Hermes' own search index."""
    from persistence.conversation.search import SearchSort
    from persistence_assembly import open_persistence_reader

    with open_persistence_reader(home) as store:
        if any_word and not (query := store.search.any_term_query(query) or ""):
            return []
        hits = store.search.search_messages(
            query, exclude_sources=skip_sources, role_filter=("user",) if by_user else ("user", "assistant"), limit=120,
            sort=SearchSort.NEWEST if newest else SearchSort.RELEVANCE, fields=("id",),
        )
    return [int(h.message_id) for h in hits]


def _quote(text: str, terms: list[str]) -> str:
    """The part of a message around the first search term, in one line."""
    text = " ".join(text.split())
    low = text.lower()
    at = min((p for t in terms if (p := low.find(t)) >= 0), default=0)
    start = max(0, min(at - QUOTE_CHARS // 3, len(text) - QUOTE_CHARS))
    return ("…" if start else "") + text[start : start + QUOTE_CHARS] + ("…" if start + QUOTE_CHARS < len(text) else "")


def search(
    home: Path, query: str, skip_sources: list[str], *, newest: bool = False, by_user: bool = False
) -> list[dict[str, Any]]:
    """The chats that mention something, each with a short quote or two.

    Hermes' session_search returns whole message windows, tool calls included. That was most of what a run read."""
    found: dict[str, dict[str, Any]] = {}
    _collect(found, home, query, _matching(home, query, skip_sources, newest, by_user))
    if len(found) < 2:  # all words in one message is a lot to ask
        _collect(found, home, query, _matching(home, query, skip_sources, newest, by_user, any_word=True))
    return list(found.values())


def _collect(found: dict[str, dict[str, Any]], home: Path, query: str, ids: list[int]) -> None:
    terms = [t.lower() for t in WORD.findall(query) if t not in ("AND", "OR", "NOT")]
    with closing(_open(home / "state.db")) as db:
        for message_id in ids:
            row = db.execute(
                """SELECT m.session_id, m.role, m.content, m.timestamp, m.display_kind, s.title
                   FROM messages m JOIN sessions s ON s.id=m.session_id WHERE m.id=? AND m.content<>''""",
                (message_id,),
            ).fetchone()
            if row is None or not _typed(row):  # a tool call that matched, or a row nobody wrote
                continue
            if row["session_id"] not in found and len(found) == HITS:
                continue
            chat = found.setdefault(
                row["session_id"], {"session_id": row["session_id"], "title": row["title"] or "", "at": 0.0, "quotes": []}
            )
            chat["at"] = max(chat["at"], row["timestamp"])
            quote = f"{row['role']}: {_quote(_text(row['content']), terms)}"
            if len(chat["quotes"]) < QUOTES and quote not in chat["quotes"]:
                chat["quotes"].append(quote)


def read(path: Path, session_id: str, skip_sources: list[str], about: str = "") -> Chat | None:
    """One chat: its newest messages, or the ones closest to what is asked about."""
    with closing(_open(path)) as db:
        head = db.execute("SELECT title, source FROM sessions WHERE id=?", (session_id,)).fetchone()
        if head is None or head["source"] in skip_sources:
            return None
        rows = db.execute(
            """SELECT id, role, content, timestamp, display_kind FROM messages
               WHERE session_id=? AND role IN ('user','assistant') AND content<>'' ORDER BY id""",
            (session_id,),
        ).fetchall()
    lines = _turns(rows)
    if not lines:
        return None
    terms = {t.lower() for t in WORD.findall(about)}
    if terms:
        score = [sum(t in text.lower() for t in terms) for _, _, text in lines]
        best = sorted((i for i, n in enumerate(score) if n), key=lambda i: (-score[i], -i))[:4]
        near = sorted({j for i in best for j in (i - 1, i, i + 1) if 0 <= j < len(lines)})
        lines = [lines[i] for i in near] or lines
    return Chat(session_id, head["title"] or "", head["source"], rows[-1]["id"], rows[-1]["timestamp"], lines)


def recent_titles(path: Path, skip_sources: list[str], now: float, days: int = 14) -> list[tuple[str, float]]:
    """What the user has been busy with lately: chat titles and their time."""
    marks = ",".join("?" * len(skip_sources)) or "''"
    with closing(_open(path)) as db:
        rows = db.execute(
            f"""SELECT title, MAX(started_at) AS at FROM sessions
                WHERE started_at>? AND title IS NOT NULL AND title<>'' AND message_count>1 AND source NOT IN ({marks})
                GROUP BY title ORDER BY at DESC LIMIT 30""",
            (now - days * 86400, *skip_sources),
        ).fetchall()
    return [(r["title"], r["at"]) for r in rows]


def count(path: Path, skip_sources: list[str]) -> int:
    marks = ",".join("?" * len(skip_sources)) or "''"
    with closing(_open(path)) as db:
        return int(db.execute(f"SELECT COUNT(*) FROM sessions WHERE source NOT IN ({marks})", skip_sources).fetchone()[0])


def title(path: Path, session_id: str) -> str:
    with closing(_open(path)) as db:
        row = db.execute("SELECT title FROM sessions WHERE id=?", (session_id,)).fetchone()
    return (row["title"] or "") if row else ""
