"""Work done ahead: a finished text that waits for the user's yes.

A run may only read. What it can add is the result itself: the config, the mail, the list, the commands. Code writes it to a
file in this plugin's own folder, sends that along with the note, and hands it to the assistant once the user has answered.
on_yes says what their yes covers. It stands in the note, so nobody agrees to more than they have read."""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import settings, watch
from .store import Store

TEXT_MIN = 80
LINE_MAX = 300
# A line that sets something to a path, a variable or a placeholder. Hermes hides whatever follows a name like PASSWORD_FILE,
# which is right in a log and breaks a script.
SETS = re.compile(r"""\s*(?:[-+]\s*)?(?:export\s+)?["']?[A-Za-z_][\w.-]*["']?\s*[:=]\s*(["']?)(?P<value>.+?)\1\s*,?\s*""")
HARMLESS = re.compile(
    r"(?:/(?:etc|run|srv|opt|home|mnt|media|var|usr|root|tmp|data|config|app)|~|\.{1,2})(?:/[\w.@+-]+)+"
    r"|\$\w+|\$\{\w+\}|<[^<>]{1,60}>|\[[^\[\]]{1,60}\]|\*{3,}"
)


def folder(home: Path) -> Path:
    return settings.data_dir(home) / "drafts"


def get(store: Store, number: Any) -> dict[str, Any] | None:
    return store.one("SELECT * FROM drafts WHERE id=?", number) if number else None


def path(home: Path, draft: dict[str, Any]) -> Path | None:
    """The file, unless it is gone. Users may edit or delete it."""
    file = folder(home) / Path(draft["file"]).name
    return file if draft["file"] and file.is_file() else None


def read(home: Path, draft: dict[str, Any]) -> str:
    file = path(home, draft)
    return file.read_text(encoding="utf-8", errors="replace") if file else ""


def objection(store: Store, cfg: settings.Settings, run_id: int, title: str, on_yes: str, text: str, number: Any) -> str:
    """Why this draft is not taken, or ""."""
    if not cfg.drafts:
        return "the user turned drafts off. Offer the note without one"
    if not title or not on_yes:
        return "title and on_yes are both needed: what this is, and what will be done once the user agrees"
    if max(len(title), len(on_yes)) > LINE_MAX:
        return f"title and on_yes are one line each, {LINE_MAX} characters at most"
    if not TEXT_MIN <= len(text) <= cfg.draft_chars:
        return f"the text needs {TEXT_MIN} to {cfg.draft_chars} characters, this has {len(text)}"
    mine = [d["id"] for d in store.rows("SELECT id FROM drafts WHERE run_id=?", run_id)]
    if number and number not in mine:
        return f"draft {number} is not from this run. Write a new one"
    if not number and len(mine) >= cfg.drafts_per_run:
        return f"no more drafts in this run. Change one of these instead by passing its draft_id: {mine}" if mine else "drafts_per_run is 0"
    return ""


def without_secrets(text: str, redact: Callable[[str], str]) -> tuple[str, list[str]]:
    """The text as it may be kept, and the lines in which something was hidden."""
    kept: list[str] = []

    def put_aside(line: str) -> str:
        sets = SETS.fullmatch(line)
        if not sets or not HARMLESS.fullmatch(sets["value"]):
            return line
        kept.append(line)
        return f"~kept-line-{len(kept) - 1}~"

    before = "\n".join(map(put_aside, text.split("\n")))
    after = redact(before)
    hidden = [line.strip() for line in after.split("\n") if line not in before.split("\n")]
    return re.sub(r"~kept-line-(\d+)~", lambda m: kept[int(m[1])], after), hidden


def save(
    store: Store, home: Path, run_id: int, *, title: str, on_yes: str, text: str, unsure: list[str], strange: bool,
    number: int | None, now: float,
) -> int:
    """Write the draft, or write it anew. strange: the run had read what others wrote, see tools.py."""
    if number:
        store.write("UPDATE drafts SET title=?, on_yes=?, strange=? WHERE id=?", title, on_yes, int(strange), number)
    else:
        number = store.write(
            "INSERT INTO drafts (title, on_yes, run_id, strange, created) VALUES (?,?,?,?,?)", title, on_yes, run_id, int(strange), now,
        )
        store.write("UPDATE drafts SET file=? WHERE id=?", f"draft-{number}{_slug(title)}.txt", number)
    folder(home).mkdir(parents=True, exist_ok=True)
    file = folder(home) / get(store, number)["file"]  # type: ignore[index]
    file.touch(mode=0o600)
    # The same signs as in the note, so that the file needs no language of its own.
    head = "\n".join([title, "", f"👍 {on_yes}", *(f"❓ {u}" for u in unsure)])
    file.write_text(f"{head}\n\n---\n\n{text}\n", encoding="utf-8")
    return number


def _slug(title: str) -> str:
    """The title as part of a file name that every system and every messenger takes. .txt, because every phone opens it."""
    plain = unicodedata.normalize("NFKD", title.lower().replace("ß", "ss")).encode("ascii", "ignore").decode()
    slug = "-".join(re.findall(r"[a-z0-9]+", plain))[:50].strip("-")
    return f"-{slug}" if slug else ""


def for_sending(home: Path, draft: dict[str, Any]) -> str:
    """The path for Hermes to attach. Marked as fresh, because a strict gateway only sends files from the last minutes."""
    file = path(home, draft)
    if file:
        os.utime(file)
    return str(file) if file else ""


def clean(store: Store, cfg: settings.Settings, home: Path, now: float) -> None:
    """Delete the files of old drafts, except for notes that are still to come."""
    coming = {watch.of(t).get("again") for t in store.open_threads()}
    for draft in store.rows("SELECT * FROM drafts WHERE file<>'' AND created<?", now - cfg.draft_days * 86400):
        notes = store.rows("SELECT id, state FROM notes WHERE draft_id=?", draft["id"])
        if any(n["state"] == "queued" or n["id"] in coming for n in notes):
            continue
        if file := path(home, draft):
            file.unlink()
        store.write("UPDATE drafts SET file='' WHERE id=?", draft["id"])
