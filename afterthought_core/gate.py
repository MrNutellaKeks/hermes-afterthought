"""The deterministic half: when to think, what may be said, when to say it. No model, no network."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import chats
from .settings import Settings
from .store import Store

KINDS = ("heads_up", "answer", "prepared", "follow_up", "idea")  # also the order in which they are sent
RUN_TIMEOUT = 25 * 60
NOTE_MIN, NOTE_MAX = 20, 700
QUEUE_MAX = 3
REPEAT_DAYS = 45
REPEAT_OVERLAP = 0.6
NOTE_TTL = 36 * 3600
USER_BUSY = 10 * 60
IDEA_GAP = 2 * 3600
MAIL_CHECK, MAIL_GAP = 3600, 3 * 3600  # count new mail every hour, wake the model for it at most every three
MAX_HOLD = 3 * 3600
UNSUPPORTED = "the source does not back this up"
REVIEW_HOLD = 14 * 3600  # long enough for the first run of the morning to look at an evening chat


# -- when to think ----------------------------------------------------------


def wake_reason(store: Store, db: Path, cfg: Settings, now: float) -> str | None:
    """Why a run is due now ("follow_up" or "idea"), or None. This is what keeps idle ticks free."""
    if store.get("paused") or cfg.is_quiet(now):
        return None
    run = store.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
    if run and run["finished"] is None and now - run["started"] < RUN_TIMEOUT:
        return None
    today = [r for r in store.rows("SELECT * FROM runs WHERE started>?", now - 90000) if cfg.day(r["started"]) == cfg.day(now)]
    if len(today) >= cfg.runs_per_day:
        return None
    if store.due_threads(now):
        return "follow_up"
    if (store.get("has_memory") or store.get("has_agenda") or cfg.google_calendar) and store.get("lookahead_day") != cfg.day(now):
        return "follow_up"
    if store.get("mail_waiting") and now - store.get("mail_look", 0) >= MAIL_GAP:
        return "follow_up"
    if chats.finished(db, store.seen(), cfg.skip_sources, now, cfg.settle_minutes, limit=1):
        return "follow_up"
    return "idea" if _idea_due(cfg, [r for r in today if r["mode"] == "idea"], now) else None


def _idea_due(cfg: Settings, tries: list[dict[str, Any]], now: float) -> bool:
    """Whether another idea run may start. One that died is made up for once a day, not over and over."""
    done = [r for r in tries if r["finished"] is not None]
    return (
        0 <= cfg.idea_hour <= cfg.local(now).hour and len(done) < cfg.ideas_per_day and len(tries) <= cfg.ideas_per_day
        and all(now - r["started"] >= IDEA_GAP for r in done)
    )


def mail_check_due(store: Store, cfg: Settings, now: float) -> bool:
    return bool(
        cfg.gmail and not store.get("paused") and not cfg.is_quiet(now)
        and now - store.get("mail_checked", 0) >= MAIL_CHECK
    )


# -- what may be said -------------------------------------------------------


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]{4,}", text.lower())}


def overlap(a: str, b: str) -> float:
    left, right = words(a), words(b)
    return len(left & right) / min(len(left), len(right)) if left and right else 0.0


@dataclass
class Draft:
    kind: str
    text: str
    why_now: str
    source: str
    topic: str
    thread_id: int | None = None


def objection(store: Store, draft: Draft, evidence: set[str], now: float) -> str | None:
    """Why this note is held back, or None when it may be queued."""
    if draft.kind not in KINDS:
        return f"unknown kind, use one of {', '.join(KINDS)}"
    if not NOTE_MIN <= len(draft.text) <= NOTE_MAX:
        return f"the text needs {NOTE_MIN} to {NOTE_MAX} characters, this has {len(draft.text)}"
    if len(draft.why_now) < 10:
        return "why_now is missing: say what makes this worth reading today"
    if not draft.topic.strip():
        return "topic is missing"
    if draft.source not in evidence:
        return (
            "the source was not read in this run. Use a URL you opened, or a ref from afterthought_begin, "
            "afterthought_memory or afterthought_github, exactly as it was given"
        )
    muted = store.get("muted", [])
    haystack = f"{draft.topic} {draft.text}".lower()
    if hit := next((m for m in muted if m.lower() in haystack), None):
        return f"the user muted '{hit}'"
    earlier = store.notes(now - REPEAT_DAYS * 86400, ("queued", "sent", "expired"))
    if len([n for n in earlier if n["state"] == "queued"]) >= QUEUE_MAX:
        return "enough notes are waiting already"
    for note in earlier:
        if overlap(note["text"], draft.text) >= REPEAT_OVERLAP:
            return f"already said in note #{note['id']}"
        same_topic = note["topic"].strip().lower() == draft.topic.strip().lower()
        if same_topic and note["verdict"] == "stop":
            return f"the user does not want notes about '{note['topic']}'"
        if same_topic and draft.kind == "idea" and note["kind"] == "idea":
            return f"there already was an idea about '{note['topic']}' (#{note['id']})"
        if draft.thread_id and note["thread_id"] == draft.thread_id and now - note["created"] < 2 * 86400:
            return f"this thread was already mentioned in note #{note['id']} less than two days ago"
    return None


# -- when to say it ---------------------------------------------------------


def daily_limit(store: Store, cfg: Settings, now: float) -> int:
    """The user's limit, or one a day after five notes in a row that nobody reacted to."""
    last = store.rows("SELECT verdict FROM notes WHERE state='sent' AND sent_at<? ORDER BY sent_at DESC LIMIT 5", now - 86400)
    ignored = len(last) == 5 and not any(n["verdict"] for n in last)
    return min(1, cfg.notes_per_day) if ignored else cfg.notes_per_day


def next_note(store: Store, cfg: Settings, now: float, last_active: float) -> dict[str, Any] | None:
    """The one note to send now, or None. Notes past their time are dropped on the way."""
    store.write("UPDATE notes SET state='expired' WHERE state='queued' AND expires_at IS NOT NULL AND expires_at<?", now)
    if store.get("paused") or cfg.is_quiet(now):
        return None
    queued = store.rows("SELECT * FROM notes WHERE state='queued'")
    if not queued:
        return None
    sent = store.rows("SELECT kind, sent_at FROM notes WHERE state='sent' ORDER BY sent_at DESC LIMIT 50")
    today = [n["kind"] for n in sent if cfg.day(n["sent_at"]) == cfg.day(now)]
    extra_ideas = max(0, min(today.count("idea"), cfg.ideas_per_day) - 1)  # they must not use up the room for the rest
    if len(today) - extra_ideas >= daily_limit(store, cfg, now):
        return None
    if sent and now - sent[0]["sent_at"] < cfg.gap_minutes * 60:
        return None
    note = min(queued, key=lambda n: (KINDS.index(n["kind"]), n["created"]))
    if now - last_active < USER_BUSY:  # mid-conversation: the note can wait, but not all day
        return note if now - note["created"] >= MAX_HOLD else None
    run = store.one("SELECT MAX(started) AS at FROM runs WHERE finished IS NOT NULL AND mode='follow_up'")
    if note["created"] < last_active and (run["at"] or 0) < last_active and now - last_active < REVIEW_HOLD:
        return None  # the user has talked since: the next run first checks whether the note still holds
    return note


def render(note: dict[str, Any], label: str) -> str:
    return f"💭 {note['text']}\n\n#{note['id']} · {label}"
