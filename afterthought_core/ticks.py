"""The two cron scripts. They run every few minutes without a model and never report on themselves."""

from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from . import JOB_SPEAK, gate, mail, profiles, settings
from .store import Store


def _log(home: Path, error: str) -> None:
    path = settings.data_dir(home) / "errors.log"
    old = path.read_text(encoding="utf-8")[-20000:] if path.exists() else ""
    path.write_text(f"{old}{time.strftime('%F %T')} {error}\n", encoding="utf-8")


def think(home: Path) -> None:
    """Decide whether a model run is due. Prints Hermes' wake gate, never any content."""
    wake = False
    try:
        store = Store(settings.data_dir(home) / "data.db")
        cfg, now = settings.load(home), time.time()
        mode = store.get("force") or gate.wake_reason(store, home, cfg, now)
        if not mode and gate.mail_check_due(store, cfg, now):
            mail.check(store, cfg, now)
            mode = gate.wake_reason(store, home, cfg, now)
        if mode:
            store.set("force", None)
            store.set("next_mode", mode)
            wake = True
    except Exception:
        _log(home, traceback.format_exc())
    print(json.dumps({"wakeAgent": wake}))


def speak(home: Path) -> None:
    """Print the one note that is due. Cron delivers what is printed, and nothing when it is empty."""
    try:
        text = _next_text(home, time.time())
    except Exception:
        _log(home, traceback.format_exc())
        text = ""
    if text:
        print(text)


def _next_text(home: Path, now: float) -> str:
    cfg = settings.load(home)
    store = Store(settings.data_dir(home) / "data.db")
    _requeue_undelivered(store, home, now)
    note = gate.next_note(store, cfg, now, profiles.last_user_activity(cfg, home, now))
    if note is None:
        return ""
    # Marked before it is printed: a crash in between loses one note, the other order could repeat it forever.
    store.write("UPDATE notes SET state='sent', sent_at=? WHERE id=?", now, note["id"])
    return gate.render(note, label(note["source"], cfg, home))


def _requeue_undelivered(store: Store, home: Path, now: float) -> None:
    """Give the last note one more try when cron says its delivery failed."""
    last = store.one("SELECT id, sent_at FROM notes WHERE state='sent' ORDER BY sent_at DESC LIMIT 1")
    if last is None or now - last["sent_at"] > 3600 or last["id"] in store.get("retried", []):
        return
    try:
        jobs = json.loads((home / "cron" / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    jobs = jobs.get("jobs", []) if isinstance(jobs, dict) else jobs
    if any(j.get("name") == JOB_SPEAK and j.get("last_delivery_error") for j in jobs):
        store.set("retried", (store.get("retried", []) + [last["id"]])[-50:])
        store.write("UPDATE notes SET state='queued', sent_at=NULL WHERE id=?", last["id"])


def label(source: str, cfg: settings.Settings, home: Path) -> str:
    """Where a note comes from, short enough for a chat line and the same in every language."""
    kind, _, rest = source.partition(":")
    profile = profiles.named(source)
    where = f"{profile} · " if profile else ""
    if kind == "chat":
        return f"💬 {where}{profiles.title(cfg, home, rest)}".strip(" ·")
    if kind == "memory":
        return f"🧠 {where}Hindsight"
    if kind == "thought":
        return f"🧠 {where}Hindsight #{rest.rpartition('/')[2]}"
    if kind == "github":
        repo, _, number = rest.partition("#")
        return f"https://github.com/{repo}" + (f"/issues/{number}" if number else "")
    if source.startswith("http"):
        return source
    if kind == "mail":
        return f"✉️ {rest.partition('|')[2]}".strip()
    return {"calendar": "📅", "google_calendar": "📅", "reminders": "☑️"}.get(kind, source)
