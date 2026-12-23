"""The tools of a run, the guard around it, and the one tool normal chats get."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Callable

from . import JOB_THINK, brief, chats, check, gate, github, settings
from .hindsight import Hindsight
from .store import SEARCHES, VERDICTS, Store

RUN_TOOLSET = "afterthought_run"
CHAT_TOOLSET = "afterthought"
# All a run may call. Everything here reads; the afterthought tools write to this plugin's own database.
ALLOWED = {
    "web_search", "web_extract",
    "mobile_devices", "mobile_calendar_events", "mobile_reminders_list", "mobile_request_result",
}
MAX_LOOKUPS = 25
LINK = re.compile(r"https?://\S+")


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
            "prepared: a step that is ready for their yes. follow_up: news on something running. idea: something new for them."
        )},
        "text": {**STR, "description": f"The message itself, at most {gate.NOTE_MAX} characters, in the user's language."},
        "why_now": {**STR, "description": "Why it is worth an interruption today. Kept for the log, not sent."},
        "topic": {**STR, "description": "Two or three words that name the subject. Reuse the topic of earlier notes on it."},
        "source": {**STR, "description": "The ref or opened URL that backs it up."},
        "thread_id": {"type": "integer"},
        "expires_at": {**STR, "description": "When it stops being useful, YYYY-MM-DDTHH:MM. Default: in 36 hours."},
    },
    ["kind", "text", "why_now", "topic", "source"],
)
DONE = _schema(
    "afterthought_done", "Finish this run. Always the last call.",
    {
        "summary": {**STR, "description": "One or two sentences: what you looked at and what came of it."},
        "considered": {"type": "array", "items": STR, "description": "What you thought of raising and why you did or did not."},
        "withdraw": {"type": "array", "items": {"type": "integer"}, "description": "Numbers of waiting notes to drop."},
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
            self.store(), settings.hermes_home() / "state.db", cfg, Hindsight.connect(cfg), time.time(), self.redact,
            self.execution(),
        )

    def memory(self, args: dict[str, Any]) -> Any:
        memory = Hindsight.connect(settings.load())
        if memory is None:
            return {"error": "no Hindsight memory is set up here, use afterthought_chats"}
        found = [self.redact(m) for m in memory.recall(str(args.get("query") or ""))]
        self.add_evidence({"memory": "\n".join(found)} if found else {})
        return {"ref": "memory", "memories": found}

    def chats(self, args: dict[str, Any]) -> Any:
        cfg, home = settings.load(), settings.hermes_home()
        query, ref = str(args.get("query") or "").strip(), str(args.get("chat") or "").strip()
        if ref:
            session_id = ref.removeprefix("chat:")
            chat = chats.read(home / "state.db", session_id, cfg.skip_sources, query)
            if chat is None:
                return {"error": f"there is no chat {ref} to read"}
            text = self.redact(chat.excerpt())
            self.add_evidence({f"chat:{session_id}": text})
            return {"ref": f"chat:{session_id}", "title": chat.title, "last_message": brief.when(cfg, chat.last_at), "text": text}
        if not query:
            return {"error": "pass a query, a chat, or both"}
        found = chats.search(
            home, query, cfg.skip_sources, newest=bool(args.get("newest")), by_user=bool(args.get("by_user"))
        )
        for chat in found:
            chat["quotes"] = [self.redact(q) for q in chat["quotes"]]
        self.add_evidence({f"chat:{c['session_id']}": "\n".join(c["quotes"]) for c in found})
        return {"chats": [
            {"ref": f"chat:{c['session_id']}", "title": c["title"], "date": brief.when(cfg, c["at"]), "quotes": c["quotes"]}
            for c in found
        ]}

    def github(self, args: dict[str, Any]) -> Any:
        found = github.look(str(args.get("ref") or ""), settings.load().gh_config_dir)
        self.add_evidence({found["ref"]: json.dumps(found, ensure_ascii=False)} if "ref" in found else {})
        return found

    def thread(self, args: dict[str, Any]) -> Any:
        store, cfg, now = self.store(), settings.load(), time.time()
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
        reason = gate.objection(store, draft, store.evidence(run["id"]), now) or self._unsupported(store, cfg, draft, run["id"], now)
        expires = _when(args["expires_at"], cfg) if args.get("expires_at") else now + gate.NOTE_TTL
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
        if failed["n"] >= check.MAX_FAILED:
            return "several notes of this run were not backed by their source, so this run sends no more"
        text = store.evidence_text(run_id, draft.source)
        if not text and draft.source.startswith("chat:"):  # a due thread names the chat it came from
            chat = chats.read(
                settings.hermes_home() / "state.db", draft.source.removeprefix("chat:"), cfg.skip_sources, draft.text
            )
            text = self.redact(chat.excerpt()) if chat else ""
        if not text:
            return "the source was not opened in this run. Open it first, then offer the note again"
        try:
            wrong = check.problem(
                self.ctx, draft.text, draft.source, text, store.other_texts(run_id, draft.source), cfg.local(now).date()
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
        considered = [str(c) for c in args.get("considered") or []]
        for number in args.get("withdraw") or []:
            store.write(
                "UPDATE notes SET state='held', held_reason='withdrawn, no longer true' WHERE id=? AND state='queued'", number
            )
        brief.finish(store, settings.load(), run, str(args.get("summary") or ""), considered, now)
        return {"finished": True}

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

    def guard(self, tool_name: str = "", **_: Any) -> dict[str, str] | None:
        """A run may read and nothing else, whatever tools other plugins or MCP servers bring along."""
        run = self.execution()
        if not run or tool_name.startswith(("afterthought_", "tool_")):
            return None
        if tool_name == "session_search" and tool_name not in settings.load().extra_tools:
            return {"action": "block", "message": "Use afterthought_chats to search or read earlier chats."}
        if tool_name not in ALLOWED and tool_name not in settings.load().extra_tools:
            return {"action": "block", "message": f"{tool_name} is not available in an afterthought run, which may only read."}
        self.lookups[run] = self.lookups.get(run, 0) + 1
        if self.lookups[run] > MAX_LOOKUPS:
            return {"action": "block", "message": "No lookups left in this run. Decide with what you have, then finish."}
        return None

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
            (NOTE, self.note), (DONE, self.done),
        ):
            self.ctx.register_tool(
                name=schema["name"], toolset=RUN_TOOLSET, schema=schema, handler=self._run_handler(handler),
                default_platforms=["cron"],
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


def opened_pages(args: Any, result: str) -> dict[str, str]:
    """The pages of a web_extract call that came back with content, by URL."""
    asked = args.get("urls") if isinstance(args, dict) else None
    asked = [asked] if isinstance(asked, str) else list(asked or [])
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
