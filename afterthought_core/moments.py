"""Dates and times in a note, checked by code: a model likes to get a weekday or an hour slightly wrong.

A weekday that does not belong to its date is always an error, so such a note is refused. For everything else the source check
gets the passages that have the dates and times of the note: a long source is cut for it, and without those passages it held
back notes that were right."""

from __future__ import annotations

import re
from datetime import date, datetime, tzinfo
from typing import Iterable, Iterator

# English and German. Two-letter names need a capital: "so" and "do" are words.
_DAYS = (
    ("Monday", "Mon", "Montag", "Mo"), ("Tuesday", "Tues", "Tue", "Dienstag", "Di"), ("Wednesday", "Wed", "Mittwoch", "Mi"),
    ("Thursday", "Thurs", "Thu", "Donnerstag", "Do"), ("Friday", "Fri", "Freitag", "Fr"),
    ("Saturday", "Sat", "Samstag", "Sonnabend", "Sa"), ("Sunday", "Sun", "Sonntag", "So"),
)
_MONTHS = (
    ("January", "Jan", "Januar", "Jänner"), ("February", "Feb", "Februar"), ("March", "Mar", "März", "Maerz", "Mär"),
    ("April", "Apr"), ("May", "Mai"), ("June", "Jun", "Juni"), ("July", "Jul", "Juli"), ("August", "Aug"),
    ("September", "Sept", "Sep"), ("October", "Oct", "Oktober", "Okt"), ("November", "Nov"),
    ("December", "Dec", "Dezember", "Dez"),
)
DAYS = {name: i for i, names in enumerate(_DAYS) for name in names}
MONTHS = {name: i for i, names in enumerate(_MONTHS, 1) for name in names}


def _any(names: Iterable[str]) -> str:
    return "|".join(sorted(names, key=len, reverse=True))


_DAY, _MONTH, _TH = rf"(?:{_any(DAYS)})", rf"(?P<name>{_any(MONTHS)})\b\.?", r"(?:st|nd|rd|th)?"
DATES = [re.compile(p) for p in (
    r"(?<!\d)(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?!\d)",
    r"(?<![\d.])(?P<day>\d{1,2})\.\s?(?P<month>\d{1,2})\.(?:\s?(?P<year>\d{4}|\d{2}))?(?![\d.]*\d)",
    rf"(?<![\d.:])(?P<day>\d{{1,2}})(?:\.|{_TH})\s*(?:of\s+)?{_MONTH}(?:,?\s+(?P<year>\d{{4}}))?(?!\d)",
    rf"\b{_MONTH}\s+(?P<day>\d{{1,2}}){_TH}(?![\d:.]*\d)(?:,?\s+(?P<year>\d{{4}}))?",
)]
BEFORE = re.compile(rf"\b(?P<day>{_DAY})\b[.,]?\s*(?:(?:den|dem|the|der|am)\s+)?$")
AFTER = re.compile(rf"^\s?\((?P<day>{_DAY})\b")
STAMP = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2})?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})")
_HALF = r"(?P<half>[ap])\.?m\b\.?"
TIMES = re.compile(
    rf"(?<![\d.:,])(?:(?P<h1>\d{{1,2}}):(?P<m1>\d{{2}})(?::\d{{2}})?(?![\d:])(?:\s?{_HALF}|(?P<exact>\s?Uhr\b))?"
    r"|(?P<h2>\d{1,2})\.(?P<m2>\d{2})(?=\s?Uhr\b)"
    r"|(?P<h3>\d{1,2})\s?Uhr\b(?:\s?(?P<m3>[0-5]\d)(?![\d.]))?"
    rf"|(?P<h4>\d{{1,2}})\s?{_HALF.replace('half', 'half4')})", re.I,
)


def _dates(text: str, today: date) -> Iterator[tuple[re.Match[str], list[date]]]:
    """The dates of a text. One without a year can be last year, this year or next year, the nearest comes first."""
    for pattern in DATES:
        for m in pattern.finditer(text):
            parts = m.groupdict()
            month, year = MONTHS.get(parts.get("name") or "") or int(parts["month"]), parts["year"]
            years = [int(year) + (2000 if len(year) == 2 else 0)] if year else [today.year - 1, today.year, today.year + 1]
            found = []
            for y in years:
                try:
                    found.append(date(y, month, int(parts["day"])))
                except ValueError:
                    continue
            if found:
                yield m, sorted(found, key=lambda d: abs(d - today))


def _times(text: str) -> Iterator[set[int]]:
    """The times of day in a text, each as the minutes after midnight it can mean."""
    for m in TIMES.finditer(text):
        g = m.groupdict()
        hour = int(g["h1"] or g["h2"] or g["h3"] or g["h4"])
        minute = int(g["m1"] or g["m2"] or g["m3"] or 0)
        half = (g["half"] or g["half4"] or "").lower()
        if hour > 24 or minute > 59 or (half and not 1 <= hour <= 12):
            continue
        at = (hour % 12 + (12 if half == "p" else 0) if half else hour % 24) * 60 + minute
        exact = half or g["exact"] or g["h2"] or g["h3"] or hour > 12 or hour == 0
        yield {at} if exact else {at, (at + 720) % 1440}


def wrong_weekday(text: str, today: date) -> str:
    """What is wrong with the first date that has the weekday of another day, or ""."""
    for m, can in _dates(text, today):
        near = BEFORE.search(text[: m.start()]) or AFTER.search(text[m.end() :])
        day = can[0]
        likely = {d.weekday() for d in can if d == day or abs((d - today).days) < 250}  # half a year away it could be either
        if near and DAYS[near["day"]] not in likely:
            return f"{day.day} {_MONTHS[day.month - 1][0]} {day.year} is a {_DAYS[day.weekday()][0]}, not a {_DAYS[DAYS[near['day']]][0]}"
    return ""


def _said(text: str, today: date, zone: tzinfo | None) -> tuple[set[date], set[int]]:
    """Every day and every minute after midnight a text can mean."""
    days, minutes = set(), set()
    for stamp in STAMP.finditer(text):  # the same moment on the user's clock
        try:
            local = datetime.fromisoformat(f"{stamp[1]}T{stamp[2]}{stamp[3].replace('Z', '+00:00')}").astimezone(zone)
        except ValueError:
            continue
        days.add(local.date())
        minutes.add(local.hour * 60 + local.minute)
    days |= {day for _, can in _dates(text, today) for day in can}
    minutes |= {at for can in _times(text) for at in can}
    return days, minutes


def shared(note: str, text: str, today: date, zone: tzinfo | None) -> int:
    """How many of the dates and times of a note stand in a text, whatever way they are written there."""
    days, minutes = _said(text, today, zone)
    return sum(bool(days & set(can)) for _, can in _dates(note, today)) + sum(bool(minutes & can) for can in _times(note))
