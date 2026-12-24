"""New mail in Gmail. Read-only, see google.py.

Links are taken out of what a run gets to see: opening one from a mail can confirm, unsubscribe or sign in."""

from __future__ import annotations

import re
from dataclasses import dataclass
from email.utils import parseaddr
from typing import Any

from . import google
from .settings import Settings
from .store import Store

SEEN = "gmail"  # what the store calls the newest mail that was looked at
FIRST_LOOK_DAYS = 2
MAX_FOUND = 10
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
# Login codes and password resets are left out altogether. English and German.
SIGN_IN = re.compile(
    r"\b(?:verification|security|log[- ]?in|sign[- ]?in|access|confirmation|one[- ]?time|2fa|"
    r"bestätigungs|sicherheits|anmelde|einmal|zugangs|verifizierungs)[- ]?(?:code|passwor[dt]|passcode|pin|link)\w*"
    r"|\b(?:otp|passcode|einmalpasswort|tan)\b"
    r"|\b(?:reset|change|new|forgot\w*|neues?|vergessen|zurücksetzen|ändern)\b.{0,30}\bpasswor[dt]"
    r"|\bpasswor[dt]\w*\b.{0,30}\b(?:reset|zurück\w*|vergessen|ändern)"
    r"|\bcode\b\D{0,25}\d{4,8}\b|\b\d{4,8}\b.{0,25}\bcode\b",
    re.I,
)
CODE = re.compile(r"((?:code|pin|tan|otp|passwor[dt])\b\W[^\n\d]{0,40})[A-Z0-9-]*\d[A-Z0-9-]{3,}", re.I)


@dataclass
class Mail:
    ref: str
    sender: str
    subject: str
    at: float
    bulk: bool

    def label(self) -> str:
        return f"{self.sender} · {self.subject}"[:140]


def new(cfg: Settings, last: int) -> tuple[list[Mail], int]:
    """Mail that came since the last look, newest last, and the time of the newest in milliseconds."""
    since = f"after:{last // 1000}" if last else f"newer_than:{FIRST_LOOK_DAYS}d"
    found = [m for m in _search(f"({cfg.mail_query}) {since}" if cfg.mail_query else since, 50) if _ms(m) > last and "SENT" not in (m.get("labelIds") or [])]
    return _heads(cfg, sorted(found, key=_ms))[-cfg.mails_per_run:], max(map(_ms, found), default=last)


def search(cfg: Settings, query: str) -> list[Mail]:
    return _heads(cfg, sorted(_search(query, MAX_FOUND), key=_ms, reverse=True)[:MAX_FOUND])


def read(cfg: Settings, ref: str) -> tuple[Mail, str] | None:
    """One mail without links and codes, plus the names of its attachments. None for one that stays closed."""
    number = ref.removeprefix("mail:")
    if not re.fullmatch(r"[0-9a-f]{6,24}", number):
        return None
    message = google.call("gmail", "get_message", messageId=number, messageFormat="PLAIN_TEXT")
    if not (heads := _heads(cfg, [message])):
        return None
    head = heads[0]
    text = CODE.sub(r"\1[code]", LINK.sub("[link]", str(message.get("plaintextBody") or message.get("snippet") or "")))
    text = re.sub(r" ?\n ?", "\n", re.sub(r"[ \t\r\xa0\u200c\u034f\xad]+", " ", text))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > cfg.mail_chars:
        text = text[:cfg.mail_chars] + "\n[...]"
    files = [str(a["filename"]) for a in message.get("attachments") or [] if a.get("filename")]
    return head, text + (f"\n\nAttachments, not opened: {', '.join(files)}" if files else "")


def _search(query: str, size: int) -> list[dict[str, Any]]:
    threads = google.call("gmail", "search_threads", query=query, pageSize=size).get("threads") or []
    return [m for t in threads for m in t.get("messages") or []]


def _ms(message: dict[str, Any]) -> int:
    return int(message.get("internalDate") or 0)


def _heads(cfg: Settings, messages: list[dict[str, Any]]) -> list[Mail]:
    """Who wrote and the subject, without mails about signing in and senders the user keeps out."""
    bulk = {f"CATEGORY_{c.upper()}" for c in cfg.mail_newsletters}
    heads = [_head(m, bulk) for m in messages if not _kept_out(cfg, str(m.get("sender") or ""))]
    return [h for h in heads if not SIGN_IN.search(h.subject)]


def _kept_out(cfg: Settings, sender: str) -> bool:
    """Whether the user listed this address, or the domain it belongs to."""
    address = (parseaddr(sender)[1] or sender).lower()
    domain = address.rpartition("@")[2]
    listed = [s.lower().removeprefix("@") for s in cfg.mail_skip_senders]
    return any(s in (address, domain) or domain.endswith(f".{s}") for s in listed)


def _head(message: dict[str, Any], bulk: set[str]) -> Mail:
    address = str(message.get("sender") or "")
    names = {n.get("emailAddress"): n.get("displayName") for n in message.get("addressDisplayNames") or []}
    subject = " ".join(LINK.sub("[link]", str(message.get("subject") or "")).split())
    return Mail(
        f"mail:{message['id']}", f"{names[address]} <{address}>" if names.get(address) else address or "unknown sender",
        subject or "(no subject)", _ms(message) / 1000, bool(bulk & set(message.get("labelIds") or [])),
    )


# -- for a run and for the hourly check ---------------------------------------


def look(store: Store, cfg: Settings) -> tuple[list[Mail], dict[str, int]]:
    """New mail, and what to remember once a run has read it. Trouble is kept for status and never stops a run."""
    if not cfg.gmail:
        return [], {}
    try:
        mails, newest = new(cfg, store.seen().get(SEEN, 0))
    except google.GoogleError as exc:
        store.set("gmail_error", str(exc))
        return [], {}
    store.set("gmail_error", "")
    return mails, {SEEN: newest}


def check(store: Store, cfg: Settings, now: float) -> None:
    """Count the new mails that are worth waking the model for. Newsletters are not."""
    store.set("mail_checked", now)
    store.set("mail_waiting", len([m for m in look(store, cfg)[0] if not m.bulk]))
