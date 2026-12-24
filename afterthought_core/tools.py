"""The tools of a run, the guard around it, and the one tool normal chats get."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from difflib import get_close_matches
from typing import Any, Callable
from urllib.parse import urlsplit

from . import JOB_THINK, MOBILE_PLUGIN, brief, check, gate, github, google, mail, points, profiles, settings
from .hindsight import Hindsight
from .store import SEARCHES, VERDICTS, Store

RUN_TOOLSET = "afterthought_run"
CHAT_TOOLSET = "afterthought"
# All a run may call. Everything here reads; the afterthought tools write to this plugin's own database.
ALLOWED = {
    "web_search", "web_extract",
    "mobile_devices", "mobile_calendar_events", "mobile_reminders_list", "mobile_request_result",
}
NEEDED = {"afterthought_begin", "afterthought_thread", "afterthought_note", "afterthought_done"}  # a run cannot do without
LINK = re.compile(r"https?://\S+")
SEEN_VERDICTS = ("used", "known", "outdated")  # what a run may conclude. Only the user themselves can say stop
MIN_WORDS = 8  # characters. A bare "yes" can belong to anything
REFUSALS = 2  # how often a run is sent back for what it left out
FROM_OTHERS = ("mail:", "calendar", "google_calendar")  # refs whose text a stranger may have written: a mail, an invitation


def clean_url(url: str) -> str:
    return url.split("#")[0].rstrip("/.,")


def _schema(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
    }


STR = {"type": "string"}
BEGIN = _schema("afterthought_begin", "Start this run: returns the instructions and everything new since the last one.", {}, [])
MEMORY = _schema(
    "afterthought_memory", "Search long-term memory about the user, their projects and past decisions.", {"query": STR}, ["query"]
)
CHATS = _schema(
    "afterthought_chats",
    "Search the user's earlier chats, or read one of them. A search returns up to six chats with short quotes. All words "
    "must match; use OR between words for any of them, and quotation marks for a phrase. Pass chat to read one chat, "
    "together with query to get the part about that.",
    {
        "query": STR,
        "chat": {**STR, "description": "A ref from an earlier result, chat:<id>."},
        "newest": {"type": "boolean", "description": "Newest messages first instead of the best match."},
        "by_user": {"type": "boolean", "description": "Only what the user wrote themselves."},
    },
    [],
)
GITHUB = _schema(
    "afterthought_github",
    "Look at a GitHub repository (owner/repo) or one issue or pull request (owner/repo#12). Read-only.",
    {"ref": STR}, ["ref"],
)
MAIL = _schema(
    "afterthought_mail",
    "Search the user's Gmail, or read one mail. A search takes words and Gmail's operators, such as from:, subject: or "
    "newer_than:7d, and returns up to ten mails with sender and subject. Read-only. Links, login codes and attachments are "
    "left out.",
    {"query": STR, "ref": {**STR, "description": "A ref from new_mail or an earlier result, mail:<id>."}},
    [],
)
THREAD = _schema(
    "afterthought_thread",
    "Open, update or close a thread: one thing that keeps moving after a chat has ended. "
    "Omit thread_id to open one, pass it to change one.",
    {
        "thread_id": {"type": "integer"},
        "title": {**STR, "description": "What it is about, in a few words. Required to open a thread."},
        "detail": {**STR, "description": "What to check or do, and what would settle it."},
        "source": {**STR, "description": "The ref it comes from, e.g. chat:<id>."},
        "check_at": {**STR, "description": "When to look again, local time, YYYY-MM-DDTHH:MM."},
        "due_at": {**STR, "description": "The real deadline or appointment, if there is one, YYYY-MM-DDTHH:MM."},
        "close": {**STR, "description": "Close the thread, with how it ended."},
    },
    [],
)
NOTE = _schema(
    "afterthought_note",
    "Offer one note to the user. It is checked first (does the source say this, repeats, muted topics) and sent later at a "
    "fitting time. "
    "When it is held back, accept that unless the reason is something you can correct.",
    {
        "kind": {"type": "string", "enum": list(gate.KINDS), "description": (
            "heads_up: a date or a change they must know. answer: a question of theirs that stayed open. "
            "prepared: a step that is ready for their yes. follow_up: news on something running. reminder: something that waits "
            "for them and was forgotten, once per thread. idea: something new for them."
        )},
        "text": {**STR, "description": "The message itself, in the user's language. limits names its greatest length."},
        "why_now": {**STR, "description": "Why it is worth an interruption today. Kept for the log, not sent."},
        "topic": {**STR, "description": "Two or three words that name the subject. Reuse the topic of earlier notes on it."},
        "source": {**STR, "description": "The ref or opened URL that backs it up."},
        "thread_id": {"type": "integer"},
        "expires_at": {**STR, "description": "When it stops being useful, YYYY-MM-DDTHH:MM, if that is soon."},
    },
    ["kind", "text", "why_now", "topic", "source"],
)
DONE = _schema(
    "afterthought_done", "Finish this run. Always the last call.",
    {
        "summary": {**STR, "description": "One or two sentences: what you looked at and what came of it."},
        "considered": {"type": "array", "items": STR, "description": "What you thought of raising and why you did or did not."},
        "withdraw": {"type": "array", "items": {"type": "integer"}, "description": "Numbers of waiting notes to drop."},
        "points": {
            "type": "array", "description": "One entry for every open point.",
            "items": {"type": "object", "required": ["point", "outcome"], "properties": {
                "point": {"type": "integer"},
                "outcome": {"type": "string", "enum": list(points.OUTCOMES)},
                "thread_id": {"type": "integer", "description": "For thread: the open thread that follows it."},
                "note": {"type": "integer", "description": "For note: the number of the note you queued."},
                "source": {**STR, "description": "For settled: the ref or URL you read in this run that shows it."},
                "reason": {**STR, "description": "For dropped: why it is not worth following."},
            }},
        },
        "reactions": {
            "type": "array", "description": "What finished chats show about earlier notes that have no reaction yet.",
            "items": {"type": "object", "required": ["number", "verdict", "chat", "words"], "properties": {
                "number": {"type": "integer", "description": "The number of the note."},
                "verdict": {"type": "string", "enum": list(SEEN_VERDICTS), "description": (
                    "used: they did it or asked for it. known: they knew already. outdated: it was wrong or no longer true."
                )},
                "chat": {**STR, "description": "The ref of the chat, chat:<id>."},
                "words": {**STR, "description": "What the user wrote there after the note, copied word for word."},
            }},
        },
    },
    ["summary"],
)
REPLY = _schema(
    "afterthought_reply",
    "Record how the user reacts to a proactive note: a message that starts with 💭 and ends with #<number>. Call it when "
    "they answer one, then help them with it. Returns the note with its reason and source.",
    {
        "number": {"type": "integer"},
        "verdict": {"type": "string", "enum": list(VERDICTS), "description": (
            "used: it helped or they want it. known: they knew already. outdated: wrong or no longer true. "
            "stop: they do not want notes on this topic."
        )},
        "reason": {**STR, "description": "What they said about it, in a few words."},
    },
    ["number", "verdict"],
)


class Tools:
    """Tool handlers and hooks, bound to one plugin context."""

    def __init__(self, ctx: Any):
        self.ctx = ctx
        self.lookups: dict[str, int] = {}
        self.refused: dict[str, int] = {}

    # -- context --------------------------------------------------------------

    def store(self) -> Store:
        return Store(settings.data_dir() / "data.db")

    def execution(self) -> str:
        """The id of the afterthought run this code is part of, or "" anywhere else."""
        run = self.ctx.current_cron_execution()
        return str(run.execution_id) if run is not None and run.job_name == JOB_THINK else ""

    def add_evidence(self, read: dict[str, str]) -> None:
        store = self.store()
        if read and (run := store.open_run(self.execution())):
            store.add_evidence(run["id"], read)

    def redact(self, text: str) -> str:
        return self.ctx.redact_text(text, force=True) if text else text

    def _run_handler(self, handler: Callable[[dict[str, Any]], Any]) -> Callable[..., str]:
        def call(args: dict[str, Any], **_: Any) -> str:
            if not self.execution():
                return json.dumps({"error": "this tool only works inside a scheduled afterthought run"})
            try:
                return json.dumps(handler(args or {}), ensure_ascii=False)
            except Exception as exc:  # a tool answers with its error, it never raises
                return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

        return call

    # -- run tools --------------------------------------------------------------

    def begin(self, args: dict[str, Any]) -> Any:
        cfg = settings.load()
        return brief.begin(
            self.store(), settings.hermes_home(), cfg, Hindsight.every(cfg), time.time(), self.redact,
            self.execution(), lambda: self.agenda(cfg),
        )

    def agenda(self, cfg: settings.Settings) -> dict[str, Any]:
        """The next days: from Google Calendar, and from a paired phone as far as it shares them."""
        start = cfg.local(time.time())
        end = start + timedelta(days=cfg.look_ahead_days)
        found = self._phone_agenda(cfg, start.astimezone(), end.astimezone())
        if cfg.google_calendar:
            store = self.store()
            try:
                found["google_calendar"] = google.events(start, end, cfg.skip_calendars)
                store.set("google_calendar_error", "")
            except google.GoogleError as exc:
                store.set("google_calendar_error", str(exc))
        return {k: v for k, v in found.items() if v}

    def _phone_agenda(self, cfg: settings.Settings, start: datetime, end: datetime) -> dict[str, Any]:
        store = self.store()
        store.set("has_agenda", False)
        if not (cfg.phone_calendar or cfg.phone_reminders) or not self.ctx.has_plugin(MOBILE_PLUGIN):
            return {}
        grants = {g for d in self._phone("mobile_devices").get("devices") or [] for g in d.get("grants") or []}
        wanted = {
            "calendar": ("calendar.read", "mobile_calendar_events", {"start": start.isoformat(), "end": end.isoformat()}),
            "reminders": ("reminders.read", "mobile_reminders_list", {"due_end": end.isoformat(), "limit": 30}),
        }
        found, trouble = {}, []
        for name, (grant, tool, args) in wanted.items():
            if grant not in grants or not getattr(cfg, f"phone_{name}"):
                continue
            store.set("has_agenda", True)
            reply = self._phone(tool, **args, wait_seconds=20, notify_when_ready=False)
            if reply.get("status") in ("pending", "running"):  # a sleeping phone may need a moment longer
                reply = self._phone("mobile_request_result", request_id=reply.get("id"), wait_seconds=20)
            if reply.get("status") == "succeeded":
                found[name] = (reply.get("result") or {}).get("data")
            else:
                trouble.append(f"{name}: {reply.get('error') or 'the phone did not answer in time'}"[:200])
        store.set("agenda_error", "; ".join(trouble))
        return found

    def _phone(self, tool: str, **args: Any) -> dict[str, Any]:
        reply = self.ctx.dispatch_tool(tool, args)
        try:
            reply = json.loads(reply) if isinstance(reply, str) else reply
        except ValueError:
            reply = None
        return reply if isinstance(reply, dict) else {}

    def memory(self, args: dict[str, Any]) -> Any:
        memories = Hindsight.every(settings.load())
        if not memories:
            return {"error": "no Hindsight memory is set up here, use afterthought_chats"}
        query = str(args.get("query") or "")
        # One after the other: a search is work for the server itself, and a small one gets too slow with several at once.
        found = {m.ref: [self.redact(t) for t in texts] for m in memories if m.wake() and (texts := m.recall(query))}
        self.add_evidence({ref: "\n".join(texts) for ref, texts in found.items()})
        return {"found": [
            {"ref": ref, "memories": texts} | ({"profile": name} if (name := profiles.named(ref)) else {})
            for ref, texts in found.items()
        ]}

    def chats(self, args: dict[str, Any]) -> Any:
        cfg, home = settings.load(), settings.hermes_home()
        query, ref = str(args.get("query") or "").strip(), str(args.get("chat") or "").strip()
        if ref:
            session_id = ref.removeprefix("chat:")
            chat = profiles.read(cfg, home, session_id, query)
            if chat is None:
                return {"error": f"there is no chat {ref} to read"}
            text = self.redact(chat.excerpt(cfg.chat_chars))
            self.add_evidence({f"chat:{session_id}": text})
            return {"ref": f"chat:{session_id}", "title": chat.title, "last_message": brief.when(cfg, chat.last_at), "text": text}
        if not query:
            return {"error": "pass a query, a chat, or both"}
        found = profiles.search(cfg, home, query, newest=bool(args.get("newest")), by_user=bool(args.get("by_user")))
        for chat in found:
            chat["quotes"] = [self.redact(q) for q in chat["quotes"]]
        self.add_evidence({f"chat:{c['session_id']}": "\n".join(c["quotes"]) for c in found})
        return {"chats": [
            {"ref": f"chat:{c['session_id']}", "title": c["title"], "date": brief.when(cfg, c["at"]), "quotes": c["quotes"]}
            | ({"profile": c["profile"]} if c["profile"] else {})
            for c in found
        ]}

    def mail(self, args: dict[str, Any]) -> Any:
        cfg = settings.load()
        query, ref = str(args.get("query") or "").strip(), str(args.get("ref") or "").strip()
        if not cfg.gmail:
            return {"error": "no inbox is connected"}
        if ref:
            found = mail.read(cfg, ref)
            if found is None:
                return {"error": f"there is no mail {ref} to read, or it stays closed: it is about signing in, or from a sender the user keeps out"}
            head, text = found
            text = self.redact(f"{head.label()}\n{brief.when(cfg, head.at)}\n\n{text}")
            self.add_evidence({ref: text})
            return {"ref": ref, "newsletter": head.bulk, "text": text}
        if not query:
            return {"error": "pass a query or a ref"}
        heads = mail.search(cfg, query)
        self.add_evidence({m.ref: self.redact(f"{m.label()}\n{brief.when(cfg, m.at)}") for m in heads})
        return {"mails": [
            {"ref": m.ref, "from": self.redact(m.sender), "subject": self.redact(m.subject), "date": brief.when(cfg, m.at)}
            for m in heads
        ]}

    def github(self, args: dict[str, Any]) -> Any:
        found = github.look(str(args.get("ref") or ""), settings.load().gh_config_dir)
        self.add_evidence({found["ref"]: json.dumps(found, ensure_ascii=False)} if "ref" in found else {})
        return found

    def thread(self, args: dict[str, Any]) -> Any:
        store, cfg, now = self.store(), settings.load(), time.time()
        run = store.open_run(self.execution())
        if run and _from_others(store.evidence(run["id"])):  # a later run must not find a stranger's link here
            args = {k: LINK.sub("[link]", v) if k in ("title", "detail") else v for k, v in args.items()}
        if run and args.get("source"):  # models drop a character of a long id now and then
            args = args | {"source": next(iter(get_close_matches(str(args["source"]), store.evidence(run["id"]), 1, 0.95)), args["source"])}
        thread_id = args.get("thread_id")
        if thread_id is None:
            title = str(args.get("title") or "").strip()
            if not title:
                return {"error": "title is required to open a thread"}
            twin = next((t for t in store.open_threads() if gate.overlap(t["title"], title) >= 0.75), None)
            if twin:
                return {"error": f"thread {twin['id']} already covers this ('{twin['title']}'), update that one"}
            thread_id = store.write(
                "INSERT INTO threads (title, detail, source, created, updated) VALUES (?,?,?,?,?)",
                title, "", str(args.get("source") or ""), now, now,
            )
        elif store.one("SELECT id FROM threads WHERE id=?", thread_id) is None:
            return {"error": f"there is no thread {thread_id}"}
        for key in ("title", "detail", "source"):
            if args.get(key):
                store.write(f"UPDATE threads SET {key}=?, updated=? WHERE id=?", self.redact(str(args[key])), now, thread_id)
        for key in ("check_at", "due_at"):
            if args.get(key):
                store.write(f"UPDATE threads SET {key}=?, updated=? WHERE id=?", _when(args[key], cfg), now, thread_id)
        if args.get("close"):
            store.write("UPDATE threads SET state='closed', outcome=?, updated=? WHERE id=?", str(args["close"]), now, thread_id)
        return {"thread_id": thread_id, "state": "closed" if args.get("close") else "open"}

    def note(self, args: dict[str, Any]) -> Any:
        store, cfg, now = self.store(), settings.load(), time.time()
        run = store.open_run(self.execution())
        if run is None:
            return {"error": "call afterthought_begin first"}
        source = str(args.get("source") or "").strip()
        source = clean_url(source) if source.startswith("http") else source
        text = LINK.sub(lambda m: "" if clean_url(m[0]) == source else m[0], str(args.get("text") or ""))
        draft = gate.Draft(
            kind=str(args.get("kind") or ""), text=self.redact(text.strip()), source=source,
            why_now=str(args.get("why_now") or "").strip(), topic=str(args.get("topic") or "").strip(),
            thread_id=args.get("thread_id"),
        )
        reason = gate.objection(store, cfg, draft, store.evidence(run["id"]), now) or self._unsupported(store, cfg, draft, run["id"], now)
        expires = _when(args["expires_at"], cfg) if args.get("expires_at") else now + cfg.note_expires_hours * 3600
        if source.startswith("mail:"):  # the sender is shown below the note, and the inbox may be gone by then
            draft.source += f"|{store.evidence_text(run['id'], source).partition(chr(10))[0]}"
        number = store.write(
            """INSERT INTO notes (kind, text, why_now, source, topic, thread_id, run_id, state, held_reason, created, expires_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            draft.kind, draft.text, draft.why_now, draft.source, draft.topic, draft.thread_id, run["id"],
            "held" if reason else "queued", reason or "", now, expires,
        )
        return {"queued": False, "held_back_because": reason} if reason else {"queued": True, "number": number}

    def _unsupported(self, store: Store, cfg: settings.Settings, draft: gate.Draft, run_id: int, now: float) -> str | None:
        """Why the source does not carry this note, or None. A check that cannot run holds nothing back, status shows it."""
        if not cfg.fact_check:
            return None
        failed = store.one(
            "SELECT COUNT(*) AS n FROM notes WHERE run_id=? AND held_reason LIKE ?", run_id, f"{gate.UNSUPPORTED}%"
        )
        if failed["n"] >= cfg.failed_checks:
            return "several notes of this run were not backed by their source, so this run sends no more"
        text = store.evidence_text(run_id, draft.source)
        if not text and draft.source.startswith("chat:"):  # a due thread names the chat it came from
            chat = profiles.read(cfg, settings.hermes_home(), draft.source.removeprefix("chat:"), draft.text)
            text = self.redact(chat.excerpt(cfg.chat_chars)) if chat else ""
        if not text and draft.source.startswith("mail:"):
            text = self.mail({"ref": draft.source}).get("text", "")
        if not text:
            return "the source was not opened in this run. Open it first, then offer the note again"
        try:
            wrong = check.problem(
                self.ctx, draft.text, draft.source, text, store.other_texts(run_id, draft.source), cfg.local(now).date(),
                cfg.news_days, cfg.tz(),
            )
        except check.CheckFailed as exc:
            store.set("check_error", str(exc))
            return None
        store.set("check_error", "")
        return f"{gate.UNSUPPORTED}: {wrong.rstrip('.')}" if wrong else None

    def done(self, args: dict[str, Any]) -> Any:
        store, now = self.store(), time.time()
        run = store.open_run(self.execution())
        if run is None:
            return {"error": "no run is open"}
        if run["mode"] == "follow_up":
            left, before = points.missing(store, run, args.get("points") or [], now), self.refused.get(run["execution"], 0)
            if left and before < REFUSALS:
                self.refused[run["execution"]] = before + 1
                return {"error": "not finished yet. Settle these, then call afterthought_done again", "left_out": left}
            points.let_go(store, run, now)
        ignored = [wrong for r in args.get("reactions") or [] if (wrong := self._seen_reaction(store, run["id"], r))]
        considered = [str(c) for c in args.get("considered") or []]
        for number in args.get("withdraw") or []:
            store.write(
                "UPDATE notes SET state='held', held_reason='withdrawn, no longer true' WHERE id=? AND state='queued'", number
            )
        store.finish_run(run["id"], str(args.get("summary") or ""), considered, now)
        return {"finished": True} | ({"reactions_not_recorded": ignored} if ignored else {})

    def _seen_reaction(self, store: Store, run_id: int, seen: Any) -> str:
        """Record what a chat shows about a note, or say why not: the user has to have written it there, after the note."""
        seen = seen if isinstance(seen, dict) else {}
        number, ref, words = seen.get("number"), str(seen.get("chat") or "").strip(), _flat(str(seen.get("words") or ""))
        note = store.one("SELECT * FROM notes WHERE id=? AND state='sent'", number)
        if note is None or note["verdict"]:
            return f"#{number}: there is no sent note without a reaction by that number"
        if seen.get("verdict") not in SEEN_VERDICTS:
            return f"#{number}: verdict must be one of {', '.join(SEEN_VERDICTS)}"
        if not ref.startswith("chat:") or ref not in store.evidence(run_id) or profiles.named(ref):
            return f"#{number}: name a chat of the user that you read in this run"
        chat = profiles.read(settings.load(), settings.hermes_home(), ref.removeprefix("chat:"))
        said = [_flat(self.redact(text)) for role, at, text in chat.lines if role == "user" and at > note["sent_at"]] if chat else []
        if len(words) < MIN_WORDS or not any(words in text for text in said):
            return f"#{number}: the user did not write these words in that chat after the note"
        store.record_verdict(number, seen["verdict"], f"seen in {ref}: {str(seen['words']).strip()[:200]}")
        return ""

    # -- chat tool --------------------------------------------------------------

    def reply(self, args: dict[str, Any], **_: Any) -> str:
        store = self.store()
        number, verdict = args.get("number"), str(args.get("verdict") or "")
        if verdict not in VERDICTS:
            return json.dumps({"error": f"verdict must be one of {', '.join(VERDICTS)}"})
        if not store.record_verdict(int(number or 0), verdict, str(args.get("reason") or "")):
            return json.dumps({"error": f"there is no sent note #{number}"})
        note = store.one("SELECT id AS number, kind, text, why_now, source, topic FROM notes WHERE id=?", number)
        return json.dumps({"recorded": verdict, "note": note}, ensure_ascii=False)

    # -- hooks --------------------------------------------------------------

    def guard(self, tool_name: str = "", args: Any = None, **_: Any) -> dict[str, str] | None:
        """A run may read and nothing else, whatever tools other plugins or MCP servers bring along."""
        run = self.execution()
        if not run or tool_name in NEEDED:
            return None
        cfg = settings.load()
        if tool_name in cfg.blocked_tools:
            return {"action": "block", "message": f"The user turned {tool_name} off. Go on without it."}
        if tool_name.startswith(("afterthought_", "tool_")):
            return None
        if tool_name == "session_search" and tool_name not in cfg.extra_tools:
            return {"action": "block", "message": "Use afterthought_chats to search or read earlier chats."}
        if tool_name not in ALLOWED and tool_name not in cfg.extra_tools:
            return {"action": "block", "message": f"{tool_name} is not available in an afterthought run, which may only read."}
        if tool_name == "web_extract" and (strange := self._strange_urls(run, args)):
            return {"action": "block", "message": (
                f"Not opened: {', '.join(strange)}. This run has read mail or calendar entries, which strangers can write. It "
                "may only open pages a search returned, or sites the user already deals with."
            )}
        self.lookups[run] = self.lookups.get(run, 0) + 1
        if self.lookups[run] > cfg.lookups_per_run:
            return {"action": "block", "message": "No lookups left in this run. Decide with what you have, then finish."}
        return None

    def _strange_urls(self, execution: str, args: Any) -> list[str]:
        """URLs a run must not open once it has read what a stranger wrote.

        A mail could tell the model to open an address with the user's data in it, and opening a link from a mail can
        confirm or unsubscribe. So a URL has to come from a search, word for word, or belong to a site the user named."""
        store = self.store()
        run = store.open_run(execution)
        if run is None or not _from_others(store.evidence(run["id"])):
            return []
        read = {r["ref"]: r["text"] for r in store.rows("SELECT ref, text FROM evidence WHERE run_id=?", run["id"])}
        found = {clean_url(u.rstrip('"\\\',)]>')) for ref, text in read.items() if ref == SEARCHES or ref.startswith("http")
                 for u in re.findall(r"https?://[^\s\"<>\\]+", text)}
        # Others may write in the chats of another profile, a bot for a community for example. So those do not count here.
        own = [text for ref, text in read.items() if ref.startswith(("chat:", "memory", "thought:")) and not profiles.named(ref)]
        own += [
            f"{t['title']} {t['detail']} {t['source']}" for t in store.open_threads()
            if not _from_others({t["source"]}) and not profiles.named(t["source"])
        ]
        return [u for u in _asked_urls(args) if clean_url(u) not in found and not _names_host("\n".join(own), u)]

    def silence(self, **_: Any) -> str | None:
        """End every run with Hermes' silence marker. Other plugins, like the mobile app's push, announce any other text."""
        return "[SILENT]" if self.execution() else None

    def observe(self, tool_name: str = "", args: Any = None, result: Any = None, **_: Any) -> None:
        """Remember what a run really opened: only that may back up a note."""
        if not self.execution():
            return
        if tool_name == "web_extract":
            self.add_evidence(opened_pages(args, str(result)))
        elif tool_name == "web_search":
            self.add_evidence({SEARCHES: str(result)})
        elif tool_name == "mobile_calendar_events":
            self.add_evidence({"calendar": self.redact(str(result))})
        elif tool_name == "mobile_reminders_list":
            self.add_evidence({"reminders": self.redact(str(result))})

    def register(self) -> None:
        for schema, handler in (
            (BEGIN, self.begin), (MEMORY, self.memory), (CHATS, self.chats), (GITHUB, self.github), (THREAD, self.thread),
            (NOTE, self.note), (DONE, self.done), (MAIL, self.mail),
        ):
            self.ctx.register_tool(
                name=schema["name"], toolset=RUN_TOOLSET, schema=schema, handler=self._run_handler(handler),
                default_platforms=["cron"], check_fn=(lambda: settings.load().gmail) if schema is MAIL else None,
            )
        self.ctx.register_tool(name=REPLY["name"], toolset=CHAT_TOOLSET, schema=REPLY, handler=self.reply)
        self.ctx.register_auxiliary_task(
            check.TASK, display_name="Afterthought source check",
            description="Compares a proactive note with its source before it is sent.",
            defaults={"reasoning_effort": "low", "timeout": 180},
        )
        self.ctx.register_hook("pre_tool_call", self.guard)
        self.ctx.register_hook("post_tool_call", self.observe)
        self.ctx.register_hook("transform_llm_output", self.silence)


def _flat(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .,!?\"'„“”…")


def _from_others(refs: set[str]) -> bool:
    return any(r.startswith(FROM_OTHERS) for r in refs)


def _names_host(text: str, url: str) -> bool:
    host = urlsplit(url if "://" in url else f"https://{url}").hostname or ""
    return bool(host and re.search(rf"(?<![\w.@-]){re.escape(host)}(?![\w-]|\.\w)", text, re.I))


def _asked_urls(args: Any) -> list[str]:
    asked = args.get("urls") if isinstance(args, dict) else None
    return [asked] if isinstance(asked, str) else [str(u) for u in asked or []]


def opened_pages(args: Any, result: str) -> dict[str, str]:
    """The pages of a web_extract call that came back with content, by URL."""
    asked = _asked_urls(args)
    start = result.find("{")
    try:
        pages = json.JSONDecoder().raw_decode(result[start:])[0].get("results") if start >= 0 else None
    except (ValueError, AttributeError):
        pages = None
    if pages is None:  # a long result is moved to a file and only previewed
        return {clean_url(u): result for u in asked if u in result}
    return {
        clean_url(p["url"]): f"{p.get('title') or ''}\n{p['content']}".strip()
        for p in pages if isinstance(p, dict) and p.get("url") and p.get("content") and not p.get("error")
    }


def _when(text: Any, cfg: settings.Settings) -> float:
    """A local time from the model as a timestamp."""
    moment = datetime.fromisoformat(str(text).strip())
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=cfg.tz()) if cfg.tz() else moment.astimezone()
    return moment.timestamp()
