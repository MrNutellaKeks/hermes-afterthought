"""Settings with defaults, readable from the gateway and from a cron script."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta, tzinfo
from datetime import time as clock
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from . import PLUGIN


def hermes_home() -> Path:
    try:
        from hermes_constants import get_hermes_home

        return Path(get_hermes_home())
    except ImportError:
        return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")


def data_dir(home: Path | None = None) -> Path:
    path = (home or hermes_home()) / "plugin-data" / PLUGIN
    path.mkdir(parents=True, exist_ok=True)
    return path


KINDS = ("heads_up", "answer", "prepared", "follow_up", "reminder", "idea")  # also the order in which they are sent
CATEGORIES = ("promotions", "social", "forums", "updates")  # Gmail's own sorting
# What a level sets. A value the user set themselves always wins.
LEVELS: dict[str, dict[str, Any]] = {
    "quiet": {
        "notes_per_day": 1, "gap_minutes": 240, "runs_per_day": 6, "idea_hour": -1, "mail_check_minutes": 120,
        "mail_gap_minutes": 360,
    },
    "normal": {},
    "active": {
        "notes_per_day": 6, "gap_minutes": 45, "runs_per_day": 24, "ideas_per_day": 2, "mail_check_minutes": 30,
        "mail_gap_minutes": 60,
    },
}
YES, NO = ("1", "true", "yes", "on"), ("0", "false", "no", "off")


def _number(default: int, low: int, high: int) -> Any:
    return field(default=default, metadata={"range": (low, high)})


def _names(*default: str, choices: tuple[str, ...] = ()) -> Any:
    return field(default_factory=lambda: list(default), metadata={"choices": choices})


def _word(default: str, choices: tuple[str, ...]) -> Any:
    return field(default=default, metadata={"choices": choices})


def _clock(default: str) -> Any:
    return field(default=default, metadata={"clock": True})


@dataclass
class Settings:
    """Everything a user can change. docs/settings.md explains each one, a test keeps it and plugin.yaml in step."""

    level: str = _word("normal", tuple(LEVELS))
    # notes
    notes_per_day: int = _number(3, 0, 50)
    gap_minutes: int = _number(90, 0, 1440)
    quiet_start: str = _clock("22:00")
    quiet_end: str = _clock("08:00")
    weekend_quiet_start: str = _clock("")
    weekend_quiet_end: str = _clock("")
    note_kinds: list[str] = _names(*KINDS, choices=KINDS)
    note_length: int = _number(700, 100, 3000)
    note_expires_hours: int = _number(36, 1, 336)
    waiting_notes: int = _number(3, 1, 20)
    repeat_days: int = _number(45, 1, 365)
    thread_gap_hours: int = _number(48, 0, 720)
    reminders_per_day: int = _number(1, 0, 10)
    reminder_days: int = _number(3, 0, 60)
    later_days: int = _number(3, 1, 60)
    busy_minutes: int = _number(10, 0, 240)
    busy_hold_hours: int = _number(3, 0, 48)
    ignored_notes: int = _number(5, 0, 50)
    # runs
    runs_per_day: int = _number(12, 0, 96)
    settle_minutes: int = _number(20, 1, 1440)
    chats_per_run: int = _number(6, 1, 20)
    chat_chars: int = _number(6000, 1000, 30000)
    first_look_days: int = _number(7, 1, 60)
    lookups_per_run: int = _number(25, 0, 200)
    extra_instructions: str = ""
    think_schedule: str = "7,37 * * * *"
    speak_schedule: str = "*/10 * * * *"
    # ideas
    idea_hour: int = _number(15, -1, 23)
    ideas_per_day: int = _number(1, 0, 10)
    idea_gap_minutes: int = _number(120, 0, 1440)
    idea_angles: list[str] = _names()
    # look ahead
    look_ahead: bool = True
    look_ahead_days: int = _number(3, 1, 14)
    # drafts
    drafts: bool = True
    drafts_per_run: int = _number(2, 0, 10)
    draft_chars: int = _number(12000, 1000, 50000)
    draft_attach: bool = True
    draft_days: int = _number(30, 1, 365)
    # watching
    watch_hours: int = _number(24, 1, 720)
    watch_days: int = _number(30, 1, 365)
    failed_jobs: bool = True
    failed_pulls: bool = True
    failure_minutes: int = _number(60, 0, 1440)
    # source check
    fact_check: bool = True
    news_days: int = _number(30, 1, 365)
    failed_checks: int = _number(3, 1, 20)
    # mail
    gmail: bool = False
    mail_query: str = "in:inbox"
    mail_check_minutes: int = _number(60, 10, 1440)
    mail_gap_minutes: int = _number(180, 0, 1440)
    mails_per_run: int = _number(25, 1, 50)
    mail_chars: int = _number(6000, 500, 30000)
    mail_newsletters: list[str] = _names("promotions", "social", "forums", choices=CATEGORIES)
    mail_skip_senders: list[str] = _names()
    mail_ignore_after: int = _number(3, 0, 50)
    # calendar
    google_calendar: bool = False
    skip_calendars: list[str] = _names()
    phone_calendar: bool = True
    phone_reminders: bool = True
    # memory
    hindsight: bool = True
    late_thoughts: bool = True
    hindsight_url: str = ""
    hindsight_bank: str = ""
    # reach
    skip_sources: list[str] = _names("cron", "subagent", "oneshot", "a2a", "api_server", "tool")
    extra_profiles: list[str] = _names()
    blocked_tools: list[str] = _names()
    extra_tools: list[str] = _names()
    gh_config_dir: str = ""
    timezone: str = field(default="", metadata={"zone": True})

    @classmethod
    def from_mapping(cls, raw: dict[str, Any] | None) -> "Settings":
        """What can be used of a mapping. Anything else keeps its default, problems() says what."""
        mine = {k: value for k, (value, _) in _read(raw).items()}
        return cls(**{**LEVELS[mine.get("level", "normal")], **mine})

    def changed(self) -> dict[str, tuple[Any, Any]]:
        """The settings that differ from their default, as (value, default)."""
        plain = Settings()
        pairs = {f.name: (getattr(self, f.name), getattr(plain, f.name)) for f in fields(self)}
        return {k: (mine, default) for k, (mine, default) in pairs.items() if mine != default}

    def tz(self) -> tzinfo | None:
        """The configured zone, or None for the machine's own."""
        return _zone(self.timezone) if self.timezone else None

    def local(self, ts: float) -> datetime:
        return datetime.fromtimestamp(ts, self.tz()).astimezone(self.tz())

    def day(self, ts: float) -> str:
        return self.local(ts).strftime("%Y-%m-%d")

    def midnight(self, ts: float, days: int = 0) -> float:
        """The start of a day, counted from the one ts falls on."""
        start = datetime.combine(self.local(ts).date() + timedelta(days=days), clock())
        return (start.replace(tzinfo=self.tz()) if self.tz() else start).timestamp()

    def is_quiet(self, ts: float) -> bool:
        """Quiet hours belong to the morning they end on, so the night before a Saturday is a weekend night."""
        now = self.local(ts)
        minute = now.hour * 60 + now.minute
        start, end = self._quiet_before(now.date())
        if (start <= minute < end) if start < end else (start > end and minute < end):
            return True
        start, end = self._quiet_before(now.date() + timedelta(days=1))
        return start > end and minute >= start

    def _quiet_before(self, morning: date) -> tuple[int, int]:
        weekend = morning.weekday() >= 5
        start = (weekend and self.weekend_quiet_start) or self.quiet_start
        end = (weekend and self.weekend_quiet_end) or self.quiet_end
        return _minutes(start) or 0, _minutes(end) or 0

    def quiet_hours(self) -> str:
        """For people."""
        week = f"{self.quiet_start} to {self.quiet_end}"
        if not (self.weekend_quiet_start or self.weekend_quiet_end):
            return week
        start, end = self.weekend_quiet_start or self.quiet_start, self.weekend_quiet_end or self.quiet_end
        return f"{week}, before Saturday and Sunday {start} to {end}"


def _zone(name: str) -> tzinfo | None:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        return None


def problems(raw: dict[str, Any] | None) -> list[str]:
    """What is wrong with the settings in config.yaml, one line each."""
    known = {f.name for f in fields(Settings)}
    unknown = [f"{key}: there is no such setting" for key in raw or {} if key not in known]
    return [f"{key}: {trouble}" for key, (_, trouble) in _read(raw).items() if trouble] + unknown


def _read(raw: dict[str, Any] | None) -> dict[str, tuple[Any, str]]:
    """The known keys of a mapping, each as a usable value and what had to be changed about it."""
    plain = Settings()
    return {
        f.name: _fit(raw[f.name], getattr(plain, f.name), f.metadata) for f in fields(Settings)
        if raw and raw.get(f.name) is not None
    }


def _fit(value: Any, default: Any, rule: Mapping[str, Any]) -> tuple[Any, str]:
    if isinstance(default, bool):
        word = str(value).strip().lower()
        return (word in YES, "") if word in YES + NO else (default, f"{value!r} is neither true nor false, using {default}")
    if isinstance(default, int):
        try:
            number = int(value)
        except (TypeError, ValueError, OverflowError):
            return default, f"{value!r} is not a number, using {default}"
        low, high = rule["range"]
        kept = min(max(number, low), high)
        return kept, "" if kept == number else f"{number} is outside {low} to {high}, using {kept}"
    if isinstance(default, list):
        if isinstance(value, str):  # typed into a terminal without the brackets
            value = value.split(",")
        if not isinstance(value, (list, tuple)):
            return default, f"{value!r} is not a list, using the default"
        items = [item for v in value if (item := str(v).strip())]
        choices = rule["choices"]
        strange = [i for i in items if choices and i not in choices]
        return [i for i in items if i not in strange], (
            f"{', '.join(strange)} left out, possible are {', '.join(choices)}" if strange else ""
        )
    text = str(value).strip()
    if "choices" in rule and text not in rule["choices"]:
        return default, f"{text!r} is not possible, only {', '.join(rule['choices'])}. Using {default}"
    if rule.get("clock") and text != default and _minutes(text) is None:
        return default, f"{text!r} is not a time like 22:30, using {default or 'the one for weekdays'}"
    if rule.get("zone") and text and _zone(text) is None:
        return default, f"{text!r} is not a time zone like Europe/Berlin, using the machine's own"
    return text, ""


def _minutes(text: str) -> int | None:
    """Minutes after midnight. YAML reads an unquoted 22:30 as the number 1350, which means the same."""
    hour, colon, minute = text.partition(":")
    try:
        value = int(hour) * 60 + int(minute) if colon else int(hour) * (60 if int(hour) < 24 else 1)
    except ValueError:
        return None
    return value if 0 <= value < 24 * 60 and (not colon or 0 <= int(minute) < 60) else None


def configured() -> dict[str, Any] | None:
    """The plugin's settings as they stand in config.yaml, or None where Hermes cannot be imported."""
    try:
        from hermes_cli.config import load_config_readonly

        config = load_config_readonly() or {}
    except Exception:  # a cron script may run without the Hermes packages
        return None
    entry = ((config.get("plugins") or {}).get("entries") or {}).get(PLUGIN) or {}
    raw = dict(entry.get("settings") or {})
    if not raw.get("timezone") and config.get("timezone"):
        raw["timezone"] = str(config["timezone"])
    return raw


def load(home: Path | None = None) -> Settings:
    """Settings from config.yaml. The last good copy is kept for processes that cannot read it."""
    snapshot = data_dir(home) / "settings.json"
    # A script knows its home. Where Hermes would open another one, its config.yaml is not ours.
    raw = configured() if home is None or home.resolve() == hermes_home().resolve() else None
    if raw is None:
        try:
            raw = json.loads(snapshot.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
    else:
        text = json.dumps(raw, ensure_ascii=False, sort_keys=True, default=str)
        try:
            if not snapshot.exists() or snapshot.read_text(encoding="utf-8") != text:
                snapshot.write_text(text, encoding="utf-8")
        except OSError:
            pass
    return Settings.from_mapping(raw)
