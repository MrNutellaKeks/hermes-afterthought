"""The deterministic half: when to think, what may be said, when to say it. No model, no network."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import moments, points, profiles
from .settings import KINDS, Settings
from .store import Store

# What a user may want to change is in settings.py. These hold the machinery together.
RUN_TIMEOUT = 25 * 60
NOTE_MIN = 20
REPEAT_OVERLAP = 0.6
UNSUPPORTED = "the source does not back this up"
REVIEW_HOLD = 14 * 3600  # long enough for the first run of the morning to look at an evening chat


def _passed(now: float, since: float, minutes: float) -> bool:
    """Whether that many minutes have gone by. Cron starts a few seconds early or late, which must not cost a whole round."""
    return now - since >= minutes * 60 - 45


def paused(store: Store, now: float) -> bool:
    """Paused for good (true), or until a time."""
    until = store.get("paused")
    return until is True or (bool(until) and now < until)


# -- when to think ----------------------------------------------------------


def wake_reason(store: Store, home: Path, cfg: Settings, now: float) -> str | None:
    """Why a run is due now ("follow_up" or "idea"), or None. This is what keeps idle ticks free."""
    if paused(store, now) or cfg.is_quiet(now):
        return None
    run = store.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
    if run and run["finished"] is None and now - run["started"] < RUN_TIMEOUT:
        return None
    today = [r for r in store.rows("SELECT * FROM runs WHERE started>?", now - 90000) if cfg.day(r["started"]) == cfg.day(now)]
    if len(today) >= cfg.runs_per_day:
        return None
    if store.due_threads(now):
        return "follow_up"
    if any(p["asked"] < points.TRIES for p in store.open_points()):  # a run died, or ended before it had answered them
        return "follow_up"
    if _can_look_ahead(store, cfg) and store.get("lookahead_day") != cfg.day(now):
        return "follow_up"
    if cfg.gmail and store.get("mail_waiting") and _passed(now, store.get("mail_look", 0), cfg.mail_gap_minutes):
        return "follow_up"
    if profiles.finished(cfg, home, store.seen(), now, limit=1):
        return "follow_up"
    return "idea" if _idea_due(cfg, [r for r in today if r["mode"] == "idea"], now) else None


def _can_look_ahead(store: Store, cfg: Settings) -> bool:
    phone = (cfg.phone_calendar or cfg.phone_reminders) and store.get("has_agenda")
    return bool(cfg.google_calendar or phone or (cfg.look_ahead and cfg.hindsight and store.get("has_memory")))


def _idea_due(cfg: Settings, tries: list[dict[str, Any]], now: float) -> bool:
    """Whether another idea run may start. One that died is made up for once a day, not over and over."""
    done = [r for r in tries if r["finished"] is not None]
    return (
        "idea" in cfg.note_kinds and 0 <= cfg.idea_hour <= cfg.local(now).hour and len(done) < cfg.ideas_per_day and len(tries) <= cfg.ideas_per_day
        and all(_passed(now, r["started"], cfg.idea_gap_minutes) for r in done)
    )


def mail_check_due(store: Store, cfg: Settings, now: float) -> bool:
    return bool(
        cfg.gmail and not paused(store, now) and not cfg.is_quiet(now)
        and _passed(now, store.get("mail_checked", 0), cfg.mail_check_minutes)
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


def objection(store: Store, cfg: Settings, draft: Draft, evidence: set[str], now: float) -> str | None:
    """Why this note is held back, or None when it may be queued."""
    if draft.kind not in KINDS:
        return f"unknown kind, use one of {', '.join(KINDS)}"
    if draft.kind not in cfg.note_kinds:
        return f"the user turned off notes of the kind {draft.kind}. Do not offer it as another kind"
    if not NOTE_MIN <= len(draft.text) <= cfg.note_length:
        return f"the text needs {NOTE_MIN} to {cfg.note_length} characters, this has {len(draft.text)}"
    if len(draft.why_now) < 10:
        return "why_now is missing: say what makes this worth reading today"
    if not draft.topic.strip():
        return "topic is missing"
    if draft.source not in evidence:
        return (
            "the source was not read in this run. Use a URL you opened, or a ref from afterthought_begin, "
            "afterthought_memory or afterthought_github, exactly as it was given"
        )
    if slip := moments.wrong_weekday(draft.text, cfg.local(now).date()):
        return f"{slip}. Look up which of the two is right"
    if draft.kind == "reminder" and (reason := _no_reminder(store, cfg, draft, now)):
        return reason
    muted = store.get("muted", [])
    haystack = f"{draft.topic} {draft.text}".lower()
    if hit := next((m for m in muted if m.lower() in haystack), None):
        return f"the user muted '{hit}'"
    topic = draft.topic.strip().lower()
    if any(n["topic"].strip().lower() == topic for n in store.rows("SELECT topic FROM notes WHERE verdict='stop'")):
        return f"the user does not want notes about '{draft.topic.strip()}'"
    earlier = store.notes(now - cfg.repeat_days * 86400, ("queued", "sent", "expired"))
    if len([n for n in earlier if n["state"] == "queued"]) >= cfg.waiting_notes:
        return "enough notes are waiting already"
    for note in earlier:
        if overlap(note["text"], draft.text) >= REPEAT_OVERLAP:
            return f"already said in note #{note['id']}"
        same_topic = note["topic"].strip().lower() == topic
        if same_topic and draft.kind == "idea" and note["kind"] == "idea":
            return f"there already was an idea about '{note['topic']}' (#{note['id']})"
        if draft.thread_id and note["thread_id"] == draft.thread_id and now - note["created"] < cfg.thread_gap_hours * 3600:
            return f"this thread was already mentioned in note #{note['id']} less than {cfg.thread_gap_hours} hours ago"
    return None


def _no_reminder(store: Store, cfg: Settings, draft: Draft, now: float) -> str:
    """A reminder has no news, so there is one per thread, and few in a day."""
    if store.one("SELECT id FROM threads WHERE id=? AND state='open'", draft.thread_id) is None:
        return "a reminder needs the thread_id of an open thread, so that it happens only once. Open the thread first"
    earlier = [n for n in store.notes(0) if n["kind"] == "reminder"]
    if again := next((n for n in earlier if n["thread_id"] == draft.thread_id), None):
        return f"the user was reminded of this before (#{again['id']}), and once is enough. Only news is worth another note"
    if len([n for n in earlier if cfg.day(n["created"]) == cfg.day(now)]) >= cfg.reminders_per_day:
        return "no more reminders today. Set check_at of the thread to tomorrow, so that a later run can offer it"
    return ""


# -- when to say it ---------------------------------------------------------


def daily_limit(store: Store, cfg: Settings, now: float) -> int:
    """The user's limit, or one a day after a row of notes that nobody reacted to."""
    last = store.rows(
        "SELECT verdict FROM notes WHERE state='sent' AND sent_at<? ORDER BY sent_at DESC LIMIT ?", now - 86400, cfg.ignored_notes
    )
    ignored = cfg.ignored_notes > 0 and len(last) == cfg.ignored_notes and not any(n["verdict"] for n in last)
    return min(1, cfg.notes_per_day) if ignored else cfg.notes_per_day


def next_note(store: Store, cfg: Settings, now: float, last_active: float) -> dict[str, Any] | None:
    """The one note to send now, or None. Notes past their time are dropped on the way."""
    store.write("UPDATE notes SET state='expired' WHERE state='queued' AND expires_at IS NOT NULL AND expires_at<?", now)
    if paused(store, now) or cfg.is_quiet(now):
        return None
    queued = store.rows("SELECT * FROM notes WHERE state='queued'")
    if not queued:
        return None
    sent = store.rows("SELECT kind, sent_at FROM notes WHERE state='sent' ORDER BY sent_at DESC LIMIT 50")
    today = [n["kind"] for n in sent if cfg.day(n["sent_at"]) == cfg.day(now)]
    extra_ideas = max(0, min(today.count("idea"), cfg.ideas_per_day) - 1)  # they must not use up the room for the rest
    if len(today) - extra_ideas >= daily_limit(store, cfg, now):
        return None
    if sent and not _passed(now, sent[0]["sent_at"], cfg.gap_minutes):
        return None
    note = min(queued, key=lambda n: (KINDS.index(n["kind"]), n["created"]))
    if now - last_active < cfg.busy_minutes * 60:  # mid-conversation: the note can wait, but not all day
        return note if now - note["created"] >= cfg.busy_hold_hours * 3600 else None
    run = store.one("SELECT MAX(started) AS at FROM runs WHERE finished IS NOT NULL AND mode='follow_up'")
    if note["created"] < last_active and (run["at"] or 0) < last_active and now - last_active < REVIEW_HOLD:
        return None  # the user has talked since: the next run first checks whether the note still holds
    return note


def render(note: dict[str, Any], label: str) -> str:
    return f"💭 {note['text']}\n\n#{note['id']} · {label}"
