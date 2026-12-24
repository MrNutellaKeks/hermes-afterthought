"""Settings with defaults, readable from the gateway and from a cron script."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any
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


@dataclass
class Settings:
    notes_per_day: int = 3
    gap_minutes: int = 90
    quiet_start: str = "22:00"
    quiet_end: str = "08:00"
    idea_hour: int = 15
    ideas_per_day: int = 1
    runs_per_day: int = 12
    settle_minutes: int = 20
    fact_check: bool = True
    calendar: bool = True
    gmail: bool = False
    google_calendar: bool = False
    timezone: str = ""
    skip_sources: list[str] = field(
        default_factory=lambda: ["cron", "subagent", "oneshot", "a2a", "api_server", "tool"]
    )
    hindsight_url: str = ""
    hindsight_bank: str = ""
    gh_config_dir: str = ""
    extra_tools: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, raw: dict[str, Any] | None) -> "Settings":
        """Known keys of the right type; anything else keeps its default."""
        values: dict[str, Any] = {}
        for f in fields(cls):
            if raw is None or f.name not in raw or raw[f.name] is None:
                continue
            default = getattr(cls(), f.name)
            value = raw[f.name]
            if isinstance(default, bool):
                values[f.name] = value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
                continue
            try:
                values[f.name] = [str(v) for v in value] if isinstance(default, list) else type(default)(value)
            except (TypeError, ValueError):
                continue
        return cls(**values)

    def tz(self) -> tzinfo | None:
        """The configured zone, or None for the machine's own."""
        try:
            return ZoneInfo(self.timezone) if self.timezone else None
        except (KeyError, ValueError, OSError):
            return None

    def local(self, ts: float) -> datetime:
        return datetime.fromtimestamp(ts, self.tz()).astimezone(self.tz())

    def day(self, ts: float) -> str:
        return self.local(ts).strftime("%Y-%m-%d")

    def is_quiet(self, ts: float) -> bool:
        now = self.local(ts)
        minute = now.hour * 60 + now.minute
        start, end = _minutes(self.quiet_start, 22 * 60), _minutes(self.quiet_end, 8 * 60)
        if start == end:
            return False
        return start <= minute < end if start < end else minute >= start or minute < end


def _minutes(text: str, fallback: int) -> int:
    try:
        hour, _, minute = text.partition(":")
        value = int(hour) * 60 + int(minute or 0)
    except ValueError:
        return fallback
    return value if 0 <= value < 24 * 60 else fallback


def _from_config() -> dict[str, Any] | None:
    """The plugin's settings from config.yaml, or None where Hermes cannot be imported."""
    try:
        from hermes_cli.config import load_config_readonly

        config = load_config_readonly() or {}
    except Exception:  # a cron script may run without the Hermes packages
        return None
    entry = ((config.get("plugins") or {}).get("entries") or {}).get(PLUGIN) or {}
    raw = dict(entry.get("settings") or {})
    raw["timezone"] = raw.get("timezone") or str(config.get("timezone") or "")
    return raw


def load(home: Path | None = None) -> Settings:
    """Settings from config.yaml. The last good copy is kept for processes that cannot read it."""
    snapshot = data_dir(home) / "settings.json"
    raw = _from_config()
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
