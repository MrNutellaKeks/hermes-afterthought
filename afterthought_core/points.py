"""Open points, and the rule that a run has to say what became of each.

Once a day Hindsight names what is still open. Runs used to read that and end without a word about it. So every point is
stored with a number, afterthought_done wants an outcome for each, and code checks the outcome. A point that no run
answers comes back in the next one."""

from __future__ import annotations

import re
from typing import Any

from .store import Store

OUTCOMES = ("thread", "note", "settled", "dropped")
TRIES = 3  # runs that may leave a point unanswered before it is given up, which /afterthought why shows
REASON_MIN = 10
DASH = re.compile(r"^(\s*)[-*•–]\s+(?=\S)")
NUMBER = re.compile(r"^(\s*)\d{1,2}[.)]\s+(?=\S)")
MEMORY = ("memory", "thought:")


def split(text: str) -> list[str]:
    """The points of an answer: its list entries, or all of it when there is no list."""
    lines = text.strip().splitlines()
    if text.strip(" .*\n").lower() in ("", "none"):
        return []
    bullet = DASH if any(map(DASH.match, lines)) else NUMBER
    marks = [m for line in lines if (m := bullet.match(line))]
    if not marks or (bullet is NUMBER and marks[0][0].strip()[:-1] != "1"):  # "25. December" is no list
        return [text.strip()]
    left = min(len(m[1]) for m in marks)
    points: list[str] = []
    gap = False
    for line in lines:
        m = bullet.match(line)
        if m and len(m[1]) == left:
            points.append(line[m.end():].strip())
        elif points and line.strip() and (line[0].isspace() or not gap):  # not the closing words after the list
            points[-1] += f"\n{line.strip()}"
        gap = not line.strip()
    return points


def missing(store: Store, run: dict[str, Any], answers: list[Any], now: float) -> list[str]:
    """Write down the outcomes that hold. Returns what this run still has to say something about."""
    trouble = {p["id"]: "no outcome given" for p in store.open_points()}
    for answer in answers:
        number = answer.get("point") if isinstance(answer, dict) else None
        if number not in trouble:
            continue
        if wrong := _objection(store, run["id"], answer):
            trouble[number] = wrong
            continue
        del trouble[number]
        outcome, why = answer["outcome"], str(answer.get("reason") or "").strip()
        if outcome in ("settled", "note"):
            why = f"{answer['source'] if outcome == 'settled' else '#' + str(answer['note'])} {why}".strip()
        store.write(
            "UPDATE points SET outcome=?, thread_id=?, reason=?, run_id=?, decided=? WHERE id=?",
            outcome, answer["thread_id"] if outcome == "thread" else None, why, run["id"], now, number,
        )
    return [f"point {number}: {wrong}" for number, wrong in trouble.items()] + [
        f"thread {t['id']} ({t['title']}) is due and was left as it is: set a new check_at or close it"
        for t in _untouched(store, run, now)
    ]


def _objection(store: Store, run_id: int, answer: dict[str, Any]) -> str:
    outcome, source = answer.get("outcome"), str(answer.get("source") or "").strip()
    if outcome == "thread":
        thread = store.one("SELECT * FROM threads WHERE id=? AND state='open'", answer.get("thread_id"))
        if thread is None:
            return "thread_id has to name an open thread. Open one first, or choose another outcome"
        return "" if thread["check_at"] or thread["due_at"] else f"thread {thread['id']} needs a check_at, or nobody looks again"
    if outcome == "note":
        known = store.one("SELECT id FROM notes WHERE id=? AND run_id=? AND state='queued'", answer.get("note"), run_id)
        return "" if known else "note has to be the number of a note you queued in this run"
    if outcome == "settled":
        if source.startswith(MEMORY) or not store.evidence_text(run_id, source):
            return "settled needs source: a chat, page or GitHub ref you read in this run that shows it. Memory alone may be behind"
        return ""
    if outcome == "dropped":
        return "" if len(str(answer.get("reason") or "").strip()) >= REASON_MIN else "dropped needs a reason"
    return f"outcome has to be one of {', '.join(OUTCOMES)}"


def _untouched(store: Store, run: dict[str, Any], now: float) -> list[dict[str, Any]]:
    return [t for t in store.due_threads(now) if t["updated"] < run["started"]]


def let_go(store: Store, run: dict[str, Any], now: float) -> None:
    """End a run that will not answer. Its points stay open for the next one, its due threads wait a day."""
    for thread in _untouched(store, run, now):
        store.write("UPDATE threads SET check_at=?, updated=? WHERE id=?", now + 86400, now, thread["id"])
