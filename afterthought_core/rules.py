"""Standing rules: "concerts only within 100 km". Said once, they hold for every later note.

The user tells their assistant, which keeps it with afterthought_rule. Assistants like to put such a sentence into their general
memory instead, where nothing here would see it. So a run also picks up rules from the chats it reads, with the user's words.

A rule can only hold a note back. No limit, no quiet hour and no permission of a run is ever read from one. A run sees them
when it begins, and the second look at each note (check.py) names those it goes against. So the model that wrote the note is
not the one that judges it, and code does the rest."""

from __future__ import annotations

import json
from typing import Any

from . import check, gate
from .settings import Settings
from .store import Store

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MOST = 30
SHORTEST, LONGEST = 8, 300


def every(store: Store) -> list[dict[str, Any]]:
    return [r | {"days": json.loads(r["days"])} for r in store.rows("SELECT * FROM rules ORDER BY id")]


def shown(rule: dict[str, Any]) -> dict[str, Any]:
    return {"rule": rule["id"], "text": rule["text"]} | ({"only_on": [DAYS[d] for d in rule["days"]]} if rule["days"] else {})


def line(rule: dict[str, Any]) -> str:
    """For people."""
    days = f" ({', '.join(DAYS[d].capitalize() for d in rule['days'])})" if rule["days"] else ""
    return f"{rule['id']}. {rule['text']}{days}" + (f", from a chat: \"{rule['said']}\"" if rule["said"] else "")


def add(store: Store, text: str, days: list[Any], now: float, replaces: Any = None, said: str = "") -> dict[str, Any] | str:
    """The new rule, or why there is none. said: the user's words, when a run found it in a chat."""
    text = " ".join(text.split())
    strange = [d for d in days if str(d).lower() not in DAYS]
    if strange:
        return f"days are {', '.join(DAYS)}, not {', '.join(map(str, strange))}"
    if not SHORTEST <= len(text) <= LONGEST:
        return f"a rule needs {SHORTEST} to {LONGEST} characters, this has {len(text)}"
    known = every(store)
    if replaces and replaces not in [r["id"] for r in known]:
        return f"there is no rule {replaces}"
    numbers = sorted({DAYS.index(str(d).lower()) for d in days})
    wanted = json.dumps(numbers if len(numbers) < len(DAYS) else [])  # every day is the same as no days
    if replaces:
        store.write("UPDATE rules SET text=?, days=?, said=? WHERE id=?", text, wanted, said, replaces)
    elif same := next((r for r in known if r["text"].lower() == text.lower()), None):
        replaces = same["id"]
        store.write("UPDATE rules SET days=? WHERE id=?", wanted, replaces)
    elif len(known) >= MOST:
        return f"there are {MOST} rules already. Remove one, or put two into one"
    else:
        replaces = store.write("INSERT INTO rules (text, days, said, created) VALUES (?,?,?,?)", text, wanted, said, now)
    return next(r for r in every(store) if r["id"] == replaces)


def remove(store: Store, number: Any) -> bool:
    return bool(store.write("DELETE FROM rules WHERE id=?", number))


def outcome(store: Store, broken: list[int]) -> tuple[str, list[int]]:
    """What follows when a note goes against these rules: why it is held back, or the weekdays it has to wait out."""
    found = [r for r in every(store) if r["id"] in broken]
    if always := next((r for r in found if not r["days"]), None):
        return f"it goes against rule {always['id']} of the user: '{always['text']}'. Do not offer it in other words", []
    return "", sorted({d for r in found for d in r["days"]})


def first_day(cfg: Settings, now: float, not_on: list[int]) -> float:
    """Now, or the start of the first day on which a note with these weekdays may go out."""
    days = next((d for d in range(8) if cfg.local(cfg.midnight(now, d)).weekday() not in not_on), 0)
    return cfg.midnight(now, days) if days else now


def apply_to_waiting(ctx: Any, store: Store, cfg: Settings, rule: dict[str, Any], now: float) -> list[int]:
    """Notes that were written before the rule and not sent yet keep to it as well. Returns those it holds back."""
    held = []
    for note in store.notes(0, ("queued",)):
        if note["asked"] or note["run_id"] == gate.BY_CODE:
            continue
        try:
            seen = check.look(ctx, note["text"], note["source"], "", [], cfg.local(now).date(), facts=False, rules=[shown(rule)])
        except check.CheckFailed as exc:
            store.set("check_error", str(exc))
            break
        reason, days = outcome(store, seen.broken)
        if reason:
            store.write("UPDATE notes SET state='held', held_reason=? WHERE id=? AND state='queued'", reason, note["id"])
            held.append(note["id"])
        elif days:
            store.write("UPDATE notes SET not_on=? WHERE id=?", json.dumps(sorted({*days, *json.loads(note["not_on"] or "[]")})), note["id"])
    return held
