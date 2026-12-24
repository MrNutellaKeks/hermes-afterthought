"""Gmail and Google Calendar through gwscli, Google's own command line.

gwscli holds the sign-in, so this plugin never sees a password or a token. Only the commands in READS are ever run, whatever
rights the sign-in has."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from . import settings

READS = {("gmail", "search_threads"), ("gmail", "get_message"), ("calendar", "list_calendars"), ("calendar", "list_events")}
# gwscli gets what it needs to find its sign-in and the way out, not Hermes' keys.
PASS_ON = {
    "PATH", "HOME", "XDG_CONFIG_HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "TMPDIR", "TEMP", "TMP", "LANG",
    "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
}
TIMEOUT = 40
MAX_CALENDARS, MAX_EVENTS = 10, 40
MADE_BY_GOOGLE = "@group.v.calendar.google.com"  # public holidays, birthdays, week numbers


class GoogleError(OSError):
    pass


def find(home: Path) -> str:
    """Where gwscli is. Cron scripts do not always have the PATH of a login shell."""
    places = (home / "bin" / "gwscli", Path.home() / ".local" / "bin" / "gwscli")
    return shutil.which("gwscli") or next((str(p) for p in places if p.is_file()), "")


def call(service: str, action: str, **flags: Any) -> dict[str, Any]:
    if (service, action) not in READS:
        raise ValueError(f"{service} {action} is not one of the read commands")
    home = settings.hermes_home()
    program = find(home)
    if not program:
        raise GoogleError("gwscli is not installed on the machine Hermes runs on")
    env = {k: v for k, v in os.environ.items() if k.upper() in PASS_ON} | {"GWSCLI_TELEMETRY_ENABLED": "0"}
    if (home / "home" / ".config" / "gwscli" / "token.json").is_file():  # signed in from Hermes' terminal in a container
        env["HOME"] = str(home / "home")
    try:
        done = subprocess.run(
            [program, service, action, *(f"--{k}={v}" for k, v in flags.items())], env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GoogleError("Google did not answer in time") from exc
    except OSError as exc:
        raise GoogleError(f"gwscli did not start: {exc}") from exc
    if done.returncode:
        raise GoogleError(_trouble(done.stderr or done.stdout))
    try:
        reply = json.loads(done.stdout or "{}")
    except ValueError as exc:
        raise GoogleError("gwscli gave an answer that is not JSON") from exc
    return reply if isinstance(reply, dict) else {}


def _trouble(text: str) -> str:
    try:
        text = " ".join(str(part.get("text", "")) for part in json.loads(text)["content"])
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    if "gwscli auth login" in text or "invalid_grant" in text:
        return "gwscli is not signed in, or not for this. Run: gwscli auth login gmail calendar --bundle=readonly"
    lines = [line.strip().removeprefix("Error: ") for line in text.splitlines() if line.strip()]
    return (lines[0] if lines else "gwscli failed without a message")[:200]


def events(start: datetime, end: datetime, skip: list[str]) -> list[dict[str, Any]]:
    """What is in the user's calendars between two local times, without what they declined and calendars they skip."""
    skipped = {s.lower() for s in skip}
    calendars = [
        c for c in call("calendar", "list_calendars").get("calendars") or []
        if not str(c.get("id")).endswith(MADE_BY_GOOGLE)
        and not skipped & {str(c.get("id")).lower(), str(c.get("summary") or "").strip().lower()}
    ]
    found = []
    for calendar in calendars[:MAX_CALENDARS]:
        reply = call(
            "calendar", "list_events", calendarId=calendar["id"], orderBy="startTime", pageSize=MAX_EVENTS,
            startTime=f"{start:%Y-%m-%dT%H:%M:%S}", endTime=f"{end:%Y-%m-%dT%H:%M:%S}",
        )
        found += [
            _event(e, str(calendar.get("summary") or "")) for e in reply.get("events") or []
            if e.get("status") != "cancelled" and _answer(e) != "declined"
        ]
    return sorted(found, key=lambda e: e["start"])[:MAX_EVENTS]


def _event(event: dict[str, Any], calendar: str) -> dict[str, Any]:
    organizer = event.get("organizer") or {}
    out = {
        "title": event.get("summary") or "(no title)", "start": _time(event.get("start")), "end": _time(event.get("end")),
        "calendar": calendar, "place": event.get("location"),
        "invited_by": None if organizer.get("self") else organizer.get("displayName") or organizer.get("email"),
        "not_answered_yet": _answer(event) == "needsAction",
    }
    return {k: v for k, v in out.items() if v}


def _answer(event: dict[str, Any]) -> str:
    return next((str(a.get("responseStatus")) for a in event.get("attendees") or [] if a.get("self")), "")


def _time(moment: dict[str, Any] | None) -> str:
    return str((moment or {}).get("dateTime") or (moment or {}).get("date") or "")
