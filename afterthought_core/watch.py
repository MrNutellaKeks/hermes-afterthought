"""What the user asked to hear about: "tell me when that pull request is merged", or "later" as the answer to a note.

A watch is a thread with a promise on it, and code keeps the promise: the thread stays open until a note about it was
accepted, or the user themselves settled it. GitHub is looked at by the cron script, so waiting costs nothing."""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from . import gate, github
from .settings import Settings
from .store import Store

RUN_LOOKS = 20  # GitHub refs one check asks for
TALK_HOURS = 3  # comments alone start a run at most this often
TALK = re.compile(r", \d+ (?:comments|reviews)")
POLLED_HOURS = 7 * 24  # a run still looks once a week at what the script watches, for what a state cannot show
GRACE_DAYS = 3
AFTER_HOURS = 7 * 24  # until an ordinary thread comes up again after a note the user had put off


def github_ref(source: str) -> str:
    """The issue, pull request or repository a source names, as owner/repo#12 or owner/repo. "" for any other page."""
    source = re.sub(r"^(?:github:|https?://(?:www\.)?github\.com/)", "", source.strip())
    parts = source.split("?")[0].partition("#issuecomment")[0].strip("/").split("/")
    if len(parts) == 4 and parts[2] in ("pull", "issues") and parts[3].isdigit():
        parts = [parts[0], f"{parts[1]}#{parts[3]}"]
    elif len(parts) == 3 and parts[2] == "releases":
        parts.pop()
    ref = "/".join(parts)
    return ref if github.REF.match(ref) else ""


def of(thread: dict[str, Any] | None) -> dict[str, Any]:
    """The promise on a thread that is still to be kept, or {}."""
    promise = json.loads(thread["watch"]) if thread and thread["watch"] else {}
    return {} if promise.get("told") else promise


def _save(store: Store, thread_id: int, promise: dict[str, Any], check_at: float, now: float) -> None:
    store.write(
        "UPDATE threads SET watch=?, check_at=?, updated=?, state='open' WHERE id=?",
        json.dumps(promise, ensure_ascii=False), check_at, now, thread_id,
    )


def next_look(promise: dict[str, Any], cfg: Settings, now: float) -> float:
    # Models like to ask for a look every hour. What the script already watches gains nothing from that.
    at = now + (POLLED_HOURS if promise.get("state") else promise.get("every") or cfg.watch_hours) * 3600
    return min(at, promise["by"]) if promise["by"] > now else at


def start(
    store: Store, cfg: Settings, now: float, *, title: str, until: str, then: str = "", source: str = "", every: int = 0,
    by: float | None = None, check_at: float | None = None,
) -> dict[str, Any]:
    """Watch something from now on. A thread that already covers it takes the promise."""
    promise: dict[str, Any] = {"until": until, "then": then, "every": max(0, every), "at": now, "by": by or now + cfg.watch_days * 86400}
    trouble = ""
    if ref := github_ref(source):
        promise["github"], source = ref, f"github:{ref}"
        try:
            promise["state"] = github.state(promise["github"], cfg.gh_config_dir)
        except github.TROUBLE as exc:
            trouble = str(exc)
    twin = next((
        t for t in store.open_threads()
        if (of(t) and t["source"] == source and "github" in promise) or (not of(t) and gate.overlap(t["title"], title) >= 0.75)
    ), None)
    thread_id = twin["id"] if twin else store.write(
        "INSERT INTO threads (title, source, created, updated) VALUES (?,?,?,?)", title, source, now, now,
    )
    if source:
        store.write("UPDATE threads SET source=? WHERE id=?", source, thread_id)
    at = check_at or next_look(promise, cfg, now)
    _save(store, thread_id, promise, at, now)
    return {
        "thread_id": thread_id, "next_look": at, "gives_up": promise["by"],
        **({"state_now": promise["state"]} if promise.get("state") else {}), **({"github_trouble": trouble} if trouble else {}),
    }


def later(store: Store, cfg: Settings, note: dict[str, Any], at: float, now: float) -> int:
    """The user put a note off. Its thread, or a new one, brings it up again at that time."""
    promise = {"again": note["id"], "at": now, "by": at + cfg.watch_days * 86400}
    thread = store.one("SELECT * FROM threads WHERE id=? AND state='open'", note["thread_id"])
    if thread and not of(thread):  # one the user already waits for keeps its own promise
        promise["keep"] = True
    else:
        thread = {"id": store.write(
            "INSERT INTO threads (title, detail, source, created, updated) VALUES (?,?,?,?,?)",
            note["topic"], note["text"], note["source"].partition("|")[0], now, now,
        )}
    _save(store, thread["id"], promise, at, now)
    return thread["id"]


def poll(store: Store, cfg: Settings, now: float) -> None:
    """Compare what is watched on GitHub with the last look. A change makes the thread due."""
    watched = [(t, p) for t in store.open_threads() if (p := of(t)).get("github")]
    for thread, promise in watched[:RUN_LOOKS]:
        before = promise.get("state")
        try:
            state = github.state(promise["github"], cfg.gh_config_dir)
        except subprocess.TimeoutExpired:
            return  # no way out right now, so the others would only wait as well
        except github.TROUBLE:
            continue  # gone, or private: the next run finds out
        if state == before or github.RUNNING in state:  # checks that still run settle by the next look
            continue
        if before and TALK.sub("", state) == TALK.sub("", before) and now - thread["updated"] < TALK_HOURS * 3600:
            continue
        if before:
            promise["changed"] = f"{before} -> {state}"
        _save(store, thread["id"], promise | {"state": state}, now if before else next_look(promise, cfg, now), thread["updated"])


def shown(store: Store, cfg: Settings, thread: dict[str, Any], when: Any) -> dict[str, Any]:
    """What a run gets to read about the promise."""
    promise = of(thread)
    if not promise:
        return {}
    if promise.get("again"):
        note = store.one("SELECT text, draft_id FROM notes WHERE id=?", promise["again"]) or {"text": "", "draft_id": None}
        return {"asked_for": {"again": f"#{promise['again']}: {note['text']}"} | ({"draft_id": note["draft_id"]} if note["draft_id"] else {})}
    return {"asked_for": {k: v for k, v in promise.items() if k in ("until", "then", "changed") and v} | {"look_by": when(cfg, promise["by"])}}


def looked(store: Store, cfg: Settings, thread: dict[str, Any], now: float, check_at: float | None = None) -> None:
    """It has not happened yet: look again later."""
    promise = of(thread)
    promise.pop("changed", None)
    if now > promise["by"] + GRACE_DAYS * 86400:  # no run managed to say that it gives up
        store.write("UPDATE threads SET state='closed', outcome='it never happened', updated=? WHERE id=?", now, thread["id"])
        return
    at = next_look(promise, cfg, now)
    _save(store, thread["id"], promise, min(at, check_at) if check_at and check_at > now else at, now)


def told(store: Store, thread: dict[str, Any], number: int, now: float) -> None:
    """The promise is kept. What was a thread before it was put off goes on as one."""
    promise = of(thread)
    _save(store, thread["id"], promise | {"told": number}, now + AFTER_HOURS * 3600, now)
    if not promise.get("keep"):
        store.write("UPDATE threads SET state='closed', outcome=? WHERE id=?", f"told the user in #{number}", thread["id"])


def untold(store: Store, cfg: Settings, number: int, now: float) -> None:
    """The note was taken back before it was sent, so the promise stands again."""
    note = store.one("SELECT thread_id FROM notes WHERE id=? AND asked=1", number)
    thread = store.one("SELECT * FROM threads WHERE id=?", note["thread_id"]) if note else None
    if thread and thread["watch"]:
        promise = json.loads(thread["watch"])
        promise.pop("told", None)
        _save(store, thread["id"], promise, next_look(promise, cfg, now), now)
        store.write("UPDATE threads SET outcome='' WHERE id=?", thread["id"])


def drop(store: Store, thread: dict[str, Any], why: str, now: float) -> None:
    """The user no longer waits for this. A thread that was there before the promise stays."""
    if of(thread).get("keep"):
        store.write("UPDATE threads SET watch='', updated=? WHERE id=?", now, thread["id"])
    else:
        store.write("UPDATE threads SET state='closed', outcome=?, updated=? WHERE id=?", why, now, thread["id"])


def react(
    store: Store, cfg: Settings, number: int, verdict: str, reason: str, now: float, at: float | None = None,
) -> dict[str, Any] | None:
    """Record what the user made of a note. "later" brings it back, anything else ends an earlier "later". None: no such note."""
    note = store.one("SELECT * FROM notes WHERE id=? AND state='sent'", number)
    if note is None:
        return None
    store.record_verdict(number, verdict, reason, now)
    for thread in store.open_threads():
        promise = of(thread)
        if promise.get("again") == number or (promise and verdict == "stop" and thread["id"] == note["thread_id"]):
            drop(store, thread, f"#{number}: {verdict}", now)
    if verdict != "later":
        return {}
    at = at or now + cfg.later_days * 86400
    return {"again_at": at, "thread_id": later(store, cfg, note, at, now)}
