"""/afterthought in a chat and `hermes afterthought` in a terminal. Same words, same answers."""

from __future__ import annotations

import json
import re
import time
from datetime import date
from typing import Any

from . import JOB_SPEAK, JOB_THINK, MOBILE_PLUGIN, check, drafts, gate, google, jobs, profiles, rules, settings, watch
from .hindsight import Hindsight
from .store import VERDICTS, Store

HELP = """/afterthought             what it is doing
/afterthought setup [to]  start, and send notes to this chat (or to, e.g. telegram:12345)
/afterthought why         the last runs, and what was held back
/afterthought threads     what it keeps an eye on
/afterthought now [idea]  run right away
/afterthought google      how to connect Gmail and Google Calendar, and whether it works
/afterthought settings    what you changed, and what does not fit
/afterthought off [2h | 3d | today | 2026-12-28]   pause, for good or until then
/afterthought on          resume
/afterthought mute <topic> | unmute <topic>
/afterthought rules       what holds for every note
/afterthought rule <text> | unrule <number>
/afterthought drafts      work it has prepared
/afterthought draft <number>   show one
/afterthought <number> used | known | outdated | no | stop | later [3d | 2026-12-28]
/afterthought drop <thread>   stop keeping an eye on it
/afterthought remove      delete its jobs"""


DOCS = "https://github.com/MrNutellaKeks/hermes-afterthought/blob/main/docs"


def _unchecked(trouble: str) -> str:
    return (
        f"The last check of a note against its source and your rules did not work: {trouble.rstrip('.')}. "
        "New notes are held back while that is so. If it stays, give the check another model: "
        "hermes model, Configure auxiliary models, Afterthought source check."
    )


def _memory(store: Store, cfg: settings.Settings) -> str:
    if not cfg.hindsight:
        return "Hindsight: turned off in the settings."
    memory = Hindsight.connect(cfg)
    if memory is None:
        return "Hindsight: not set up. Works without, but there is no daily look ahead."
    trouble = store.get("memory_error")
    late = f"\nIts last long question (look ahead or idea) got no answer: {trouble}. That run went on without it." if trouble else ""
    return memory.status() + late


def _other_profiles(cfg: settings.Settings) -> list[str]:
    if not cfg.extra_profiles:
        return []
    home = settings.hermes_home()
    asked = {m.name: m for m in Hindsight.every(cfg)}
    lines = []
    for other in profiles.others(cfg, home):
        if other.name in asked:
            memory = asked[other.name].status()
        elif cfg.hindsight and Hindsight.of(other, None):
            memory = "Hindsight: a bank that is already asked above."
        else:
            memory = "Hindsight: none."
        lines.append(f"Profile {other.name}: {profiles.reach(cfg, other)}. {memory}")
    return lines + [f"Profile {name}: there is none by that name." for name in profiles.missing(cfg, home)]


GOOGLE = {
    "gmail": ("Gmail", lambda: google.call("gmail", "search_threads", query="in:inbox", pageSize=1)),
    "google_calendar": ("Google Calendar", lambda: google.call("calendar", "list_calendars")),
}
GOOGLE_HELP = """To connect Google, on the machine Hermes runs on and as the same user:
1. Install gwscli, Google's own command line: https://developers.google.com/workspace/guides/workspace-cli
2. Open https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true, \
create the client and download its JSON file.
3. gwscli auth setup --oauth_client_file=<that file>
4. gwscli auth login gmail calendar --bundle=readonly
5. Turn on gmail and google_calendar in the settings of this plugin."""


def pause_end(text: str, cfg: settings.Settings, now: float) -> float | bool | None:
    """When a pause ends: True for never, None when the words make no sense."""
    text = text.strip().lower().removeprefix("until ").removeprefix("for ")
    if not text:
        return True
    if text == "today":
        return cfg.midnight(now, 1)
    if match := re.fullmatch(r"(\d{1,4}) ?(m|min|minutes?|h|hours?|d|days?)", text):
        return now + int(match[1]) * {"m": 60, "h": 3600, "d": 86400}[match[2][0]] if int(match[1]) else None
    try:
        days = (date.fromisoformat(text) - cfg.local(now).date()).days
    except ValueError:
        return None
    return cfg.midnight(now, days) if days > 0 else None


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= 140 else f"{text[:139]}…"


def _paused(cfg: settings.Settings, until: float | bool) -> str:
    return "Paused." if until is True else f"Paused until {cfg.local(until):%d.%m. %H:%M}."


class Commands:
    def __init__(self, ctx: Any):
        self.ctx = ctx
        self.terminal_mode = False

    def store(self) -> Store:
        return Store(settings.data_dir() / "data.db")

    def slash(self, raw_args: str, *, source: Any = None, **_: Any) -> str:
        here = ""
        if source is not None and getattr(source, "chat_id", None):
            platform = getattr(source.platform, "value", source.platform)
            thread = f":{source.thread_id}" if getattr(source, "thread_id", None) else ""
            here = "" if platform == "local" else f"{platform}:{source.chat_id}{thread}"
        return self.run(raw_args.split(), here)

    def run(self, args: list[str], here: str = "") -> str:
        verb, rest = (args[0].lower() if args else "status"), args[1:]
        try:
            if verb.isdigit():
                return self._verdict(int(verb), rest)
            action = getattr(self, f"_do_{verb}", None)
            if action is None:
                return HELP
            return action(rest, here)
        except jobs.JobError as exc:
            return f"Cron refused: {exc}"

    # -- actions --------------------------------------------------------------

    def _do_setup(self, rest: list[str], here: str) -> str:
        deliver = rest[0] if rest else here
        if not deliver:
            return "Where should notes go? For example: afterthought setup telegram:12345 (or run it in that chat)."
        jobs.setup(self.ctx, deliver)
        store, cfg = self.store(), settings.load()
        store.set("has_memory", bool(Hindsight.every(cfg)))
        store.set("schedules", [cfg.think_schedule, cfg.speak_schedule])
        store.set("paused", False)
        trouble = check.trial(self.ctx, cfg.local(time.time()).date()) if cfg.fact_check or rules.every(store) else ""
        store.set("check_error", trouble)
        return (
            f"Set up. Notes go to {deliver}, at most {cfg.notes_per_day} a day. "
            f"Quiet hours: {cfg.quiet_hours()}. See /afterthought why for what it thinks about.\n"
            + "\n".join([_memory(store, cfg), *_other_profiles(cfg), *([_unchecked(trouble)] if trouble else [])])
        )

    def _do_status(self, rest: list[str], here: str) -> str:
        store, cfg, now = self.store(), settings.load(), time.time()
        found = jobs.find(self.ctx)
        if len(found) < 2:
            return "Not set up. Run /afterthought setup in the chat that should get the notes."
        sent = store.notes(now - 30 * 86400, ("sent",))
        verdicts = {v: len([n for n in sent if n["verdict"] == v]) for v in VERDICTS}
        run = store.one("SELECT * FROM runs WHERE finished IS NOT NULL ORDER BY id DESC LIMIT 1")
        lines = [
            _paused(cfg, store.get("paused")) if gate.paused(store, now) else f"On. Notes go to {found[JOB_SPEAK].get('deliver')}.",
            f"Waiting to be sent: {len(store.notes(0, ('queued',)))}. Sent in 30 days: {len(sent)} "
            f"({', '.join(f'{k} {n}' for k, n in verdicts.items())}).",
            f"Open threads: {len(store.open_threads())}, {len([t for t in store.open_threads() if watch.of(t)])} of them because you asked. Limit today: {gate.daily_limit(store, cfg, now)}.",
            f"Last run {cfg.local(run['finished']):%d.%m. %H:%M}: {run['summary']}" if run else "No run finished yet.",
            _memory(store, cfg),
            *_other_profiles(cfg),
        ]
        if store.get("force"):
            lines.append("The run you asked for has not begun. If that stays so: hermes afterthought now")
        for key, (name, _) in GOOGLE.items():
            if getattr(cfg, key):
                lines.append(f"{name}: {store.get(f'{key}_error') or 'on'}.")
        if store.get("github_error"):
            lines.append(f"GitHub: the last look for failed checks had trouble. {store.get('github_error')}")
        if (cfg.phone_calendar or cfg.phone_reminders) and self.ctx.has_plugin(MOBILE_PLUGIN):
            lines.append(f"Calendar and reminders on the phone: {self._agenda(store)}")
        failed = [n for n in (JOB_THINK, JOB_SPEAK) if found[n].get("last_status") not in (None, "ok")]
        lines += [f"The last {name} run failed, see: hermes cron runs" for name in failed]
        laid_down = rules.every(store)
        if store.get("check_error") and (cfg.fact_check or laid_down):
            lines.append(_unchecked(store.get("check_error")))
        if laid_down:
            lines.append(f"Rules: {len(laid_down)}, see /afterthought rules.")
        if store.get("muted"):
            lines.append(f"Muted: {', '.join(store.get('muted'))}")
        if store.get("schedules", [cfg.think_schedule, cfg.speak_schedule]) != [cfg.think_schedule, cfg.speak_schedule]:
            lines.append(f"The schedules in the settings are not in use yet. Run: afterthought setup {found[JOB_SPEAK].get('deliver')}")
        lines += [f"Setting {p}" for p in settings.problems(settings.configured())]
        return "\n".join(lines)

    def _agenda(self, store: Store) -> str:
        if trouble := store.get("agenda_error"):
            return f"shared, but the last look had trouble. {trouble}"
        if store.get("has_agenda"):
            return "shared."
        return "not shared. In the Hermes app: Settings, Device Access."

    def _do_settings(self, rest: list[str], here: str) -> str:
        shown = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
        cfg, raw = settings.load(), settings.configured() or {}
        by_level = {k: v for k, v in settings.LEVELS[cfg.level].items() if raw.get(k) is None}
        mine = {k: v for k, v in cfg.changed().items() if k != "level" and k not in by_level}
        lines = [f"{k}: {shown(value)} (default {shown(default)})" for k, (value, default) in mine.items()]
        lines = ["You changed:", *lines] if lines else ["Everything else is at its default."]
        level = f", which sets {', '.join(f'{k} {v}' for k, v in by_level.items())}" if by_level else ""
        lines.insert(0, f"Level {cfg.level}{level}.")
        lines += [f"Does not fit: {p}" for p in settings.problems(settings.configured())]
        return "\n".join([*lines, "Change them under Settings, Plugins, or with: hermes plugins config afterthought", f"{DOCS}/settings.md"])

    def _do_google(self, rest: list[str], here: str) -> str:
        cfg, lines, failed = settings.load(), [], False
        for key, (name, probe) in GOOGLE.items():
            try:
                probe()
                state = "answers"
            except google.GoogleError as exc:
                state, failed = str(exc), True
            lines.append(f"{name}: {state}. " + ("Turned on." if getattr(cfg, key) else f"Turned off, the setting is {key}."))
        return "\n".join(lines) + (f"\n\n{GOOGLE_HELP}" if failed else "")

    def _do_why(self, rest: list[str], here: str) -> str:
        store, cfg = self.store(), settings.load()
        lines: list[str] = []
        for run in store.rows("SELECT * FROM runs WHERE finished IS NOT NULL ORDER BY id DESC LIMIT 5"):
            lines.append(f"{cfg.local(run['started']):%d.%m. %H:%M} {run['mode']}: {run['summary']}")
            lines += [f"  - {c}" for c in json.loads(run["considered"])]
            for point in store.rows("SELECT * FROM points WHERE run_id=? ORDER BY id", run["id"]):
                became = f"thread {point['thread_id']}" if point["thread_id"] else point["outcome"]
                lines.append(f"  - open point, {became}: {_short(point['text'])}" + (f" ({point['reason']})" if point["reason"] else ""))
            for note in store.rows("SELECT * FROM notes WHERE run_id=? ORDER BY id", run["id"]):
                state = f"held back, {note['held_reason']}" if note["state"] == "held" else note["state"]
                lines.append(f"  #{note['id']} {state}: {_short(note['text'])}")
        by_code = store.rows(
            "SELECT * FROM points WHERE outcome<>'' AND run_id IS NULL AND decided>? ORDER BY decided DESC LIMIT 5", time.time() - 3 * 86400
        )
        lines += ["Settled without a run:"] * bool(by_code)
        lines += [f"  - open point, {p['outcome']}: {_short(p['text'])} ({p['reason']})" for p in by_code]
        return "\n".join(lines) or "No run finished yet."

    def _do_threads(self, rest: list[str], here: str) -> str:
        cfg = settings.load()
        lines = []
        for t in self.store().open_threads():
            when = f" (looks again {cfg.local(t['check_at']):%d.%m. %H:%M})" if t["check_at"] else ""
            promise = watch.of(t)
            asked = f", you put off #{promise['again']}" if promise.get("again") else f", you asked: {promise['until']}" if promise else ""
            lines.append(f"{t['id']}. {t['title']}{asked}{when}")
        return "\n".join(lines) or "No open threads."

    def _do_drop(self, rest: list[str], here: str) -> str:
        store = self.store()
        thread = store.one("SELECT * FROM threads WHERE id=? AND state='open'", rest[0]) if rest else None
        if thread is None:
            return "Which one? /afterthought threads shows the numbers."
        store.write("UPDATE threads SET state='closed', outcome='dropped by the user', updated=? WHERE id=?", time.time(), thread["id"])
        return f"Dropped: {thread['title']}"

    def _do_rules(self, rest: list[str], here: str) -> str:
        return "\n".join(map(rules.line, rules.every(self.store()))) or "No rules. Tell your assistant what you never want to hear, or: /afterthought rule <text>"

    def _do_rule(self, rest: list[str], here: str) -> str:
        store, now = self.store(), time.time()
        if not rest:
            return self._do_rules(rest, here)
        made = rules.add(store, " ".join(rest), [], now)
        if isinstance(made, str):
            return f"Not kept: {made}."
        held = rules.apply_to_waiting(self.ctx, store, settings.load(), made, now)
        return f"Kept as rule {rules.line(made)}" + (f"\nHeld back because of it: {', '.join(f'#{n}' for n in held)}" if held else "")

    def _do_unrule(self, rest: list[str], here: str) -> str:
        gone = bool(rest) and rest[0].isdigit() and rules.remove(self.store(), int(rest[0]))
        return f"Rule {rest[0]} is gone." if gone else "Which one? /afterthought rules shows the numbers."

    def _do_drafts(self, rest: list[str], here: str) -> str:
        store, cfg, lines = self.store(), settings.load(), []
        for draft in store.rows("SELECT * FROM drafts WHERE file<>'' ORDER BY id DESC LIMIT 15"):
            note = store.one("SELECT * FROM notes WHERE draft_id=? ORDER BY id DESC LIMIT 1", draft["id"])
            state = f"#{note['id']} {note['verdict'] or note['state']}" if note else "no note"
            lines.append(f"{draft['id']}. {draft['title']} ({cfg.local(draft['created']):%d.%m.}, {state})")
        return "\n".join(lines) or "No drafts."

    def _do_draft(self, rest: list[str], here: str) -> str:
        draft = drafts.get(self.store(), rest[0]) if rest else None
        text = drafts.read(settings.hermes_home(), draft) if draft else ""
        return text or "Which one? /afterthought drafts shows the numbers."

    def _do_now(self, rest: list[str], here: str) -> str:
        store = self.store()
        store.set("force", "idea" if rest[:1] == ["idea"] else "follow_up")
        jobs.run_now(self.ctx, terminal=self.terminal_mode)
        # In a terminal the run is over by now. The script clears this mark when it starts one, and cron reports a
        # success either way.
        if self.terminal_mode and store.get("force"):
            to = jobs.find(self.ctx)[JOB_SPEAK].get("deliver")
            return f"No run began. If cron names no reason above, have the scripts written anew: hermes afterthought setup {to}"
        return "Started. /afterthought why shows what came of it."

    def _do_off(self, rest: list[str], here: str) -> str:
        cfg = settings.load()
        until = pause_end(" ".join(rest), cfg, time.time())
        if until is None:
            return "Off for how long? For example: off 2h, off 3d, off today, off 2026-12-28 (until that day), or just off."
        self.store().set("paused", until)
        return f"{_paused(cfg, until)} /afterthought on resumes{'' if until is True else ' earlier'}."

    def _do_on(self, rest: list[str], here: str) -> str:
        self.store().set("paused", False)
        return "On."

    def _do_mute(self, rest: list[str], here: str) -> str:
        store, topic = self.store(), " ".join(rest)
        if topic:
            store.set("muted", sorted({*store.get("muted", []), topic}))
        return f"Muted: {', '.join(store.get('muted', [])) or 'nothing'}"

    def _do_unmute(self, rest: list[str], here: str) -> str:
        store, topic = self.store(), " ".join(rest).lower()
        store.set("muted", [m for m in store.get("muted", []) if m.lower() != topic])
        return f"Muted: {', '.join(store.get('muted', [])) or 'nothing'}"

    def _do_remove(self, rest: list[str], here: str) -> str:
        self.store().set("schedules", None)
        return f"Removed {jobs.remove(self.ctx)} jobs. Now: hermes plugins remove afterthought"

    def _do_help(self, rest: list[str], here: str) -> str:
        return HELP

    def _verdict(self, number: int, rest: list[str]) -> str:
        verdict = rest[0].lower() if rest else ""
        if verdict not in VERDICTS:
            return f"Say one of: {', '.join(VERDICTS)}"
        cfg, now, words = settings.load(), time.time(), " ".join(rest[1:])
        at = pause_end(words, cfg, now) if verdict == "later" and words else None
        if verdict == "later" and words and at is None:
            return "Later when? For example: later 3d, later 2026-12-28, or just later."
        done = watch.react(self.store(), cfg, number, verdict, words, now, at)
        if done is None:
            return f"There is no sent note #{number}."
        return f"Noted: #{number} {verdict}." + (f" It comes back {cfg.local(done['again_at']):%d.%m. %H:%M}." if done else "")

    # -- terminal --------------------------------------------------------------

    def argparse(self, parser: Any) -> None:
        parser.add_argument("words", nargs="*", help="setup <to>, status, why, threads, now [idea], google, settings, on, off, mute, rules, rule <text>, drafts, draft <number>, drop <thread>, <note> <reaction>, remove")
        parser.set_defaults(func=self.terminal)

    def terminal(self, args: Any) -> None:
        self.terminal_mode = True
        print(self.run(list(getattr(args, "words", []) or [])))
