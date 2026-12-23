"""Run with: python -m unittest discover -s tests"""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from afterthought_core import JOB_SPEAK, JOB_THINK, brief, chats, check, gate, github, hindsight, jobs, settings, ticks, tools  # noqa: E402
from afterthought_core.commands import Commands  # noqa: E402
from afterthought_core.hindsight import Hindsight  # noqa: E402
from afterthought_core.settings import Settings  # noqa: E402
from afterthought_core.store import Store  # noqa: E402

UTC = Settings(timezone="UTC")
NOON = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc).timestamp()
HOUR = 3600


def state_db(path: Path, messages: list[tuple]) -> Path:
    """messages: (session, source, role, content, time[, display_kind])"""
    db = sqlite3.connect(path)
    db.executescript(
        """CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, title TEXT, started_at REAL, message_count INTEGER);
           CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL,
                                  display_kind TEXT);"""
    )
    for session, source, role, content, at, *kind in messages:
        db.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?,?,9)", (session, source, f"Title {session}", at))
        db.execute(
            "INSERT INTO messages (session_id, role, content, timestamp, display_kind) VALUES (?,?,?,?,?)",
            (session, role, content, at, kind[0] if kind else None),
        )
    db.commit()
    db.close()
    return path


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.store = Store(settings.data_dir(self.home) / "data.db")
        for target in ("afterthought_core.settings.hermes_home",):
            patcher = mock.patch(target, lambda: self.home)
            patcher.start()
            self.addCleanup(patcher.stop)

    def queue(self, text="The certificate of example.org runs out on Friday.", at=NOON - HOUR, **over) -> int:
        row = {"kind": "heads_up", "source": "memory", "topic": "certificate", "state": "queued", "expires_at": None,
               "sent_at": None, "verdict": "", "thread_id": None, **over}
        return self.store.write(
            """INSERT INTO notes (kind, text, source, topic, state, created, expires_at, sent_at, verdict, thread_id)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            row["kind"], text, row["source"], row["topic"], row["state"], at, row["expires_at"], row["sent_at"],
            row["verdict"], row["thread_id"],
        )


class SettingsTest(Base):
    def test_quiet_hours_across_midnight(self):
        at = lambda h: datetime(2026, 12, 22, h, 30, tzinfo=timezone.utc).timestamp()  # noqa: E731
        self.assertEqual([UTC.is_quiet(at(h)) for h in (7, 8, 21, 22)], [True, False, False, True])

    def test_wrong_types_keep_defaults(self):
        cfg = Settings.from_mapping({"notes_per_day": "many", "gap_minutes": "15", "unknown": 1, "quiet_start": "99:99"})
        self.assertEqual((cfg.notes_per_day, cfg.gap_minutes), (3, 15))
        self.assertFalse(cfg.is_quiet(NOON))


class ChatsTest(Base):
    def test_only_finished_human_chats_with_answers_not_progress(self):
        db = state_db(self.home / "state.db", [
            ("done", "telegram", "user", "Is the PR merged?", NOON - 5 * HOUR),
            ("done", "telegram", "assistant", "Looking it up.", NOON - 5 * HOUR + 1),
            ("done", "telegram", "assistant", "Not yet, CI is red.", NOON - 5 * HOUR + 2),
            ("done", "telegram", "user", "[IMPORTANT: background process ended]", NOON - 4 * HOUR, "process_complete"),
            ("live", "local", "user", "still typing", NOON - 60),
            ("job", "cron", "user", "prompt", NOON - 5 * HOUR),
            ("talk", "local", "assistant", "nobody said a word", NOON - 5 * HOUR),
        ])
        found = chats.finished(db, {}, UTC.skip_sources, NOON, 20)
        self.assertEqual([c.session_id for c in found], ["done"])
        self.assertEqual(found[0].excerpt(), "user: Is the PR merged?\nassistant: Not yet, CI is red.")
        self.assertEqual(chats.finished(db, {"done": found[0].last_id}, UTC.skip_sources, NOON, 20), [])
        self.assertEqual(chats.last_user_activity(db, UTC.skip_sources, NOON), NOON - 60)

    def test_attachments_and_long_chats(self):
        parts = json.dumps([{"type": "text", "text": "look at this"}, {"type": "image_url", "image_url": {}}])
        rows = [("a", "local", "user", parts, NOON - 9 * HOUR)]
        rows += [("a", "local", "user", f"{i} " + "x" * 900, NOON - 8 * HOUR + i) for i in range(20)]
        chat = chats.finished(state_db(self.home / "state.db", rows), {}, [], NOON, 20)[0]
        self.assertEqual(chat.lines[0][2], "look at this")
        self.assertLess(len(chat.excerpt()), chats.CHAT_CHARS + 1000)
        self.assertTrue(chat.excerpt().startswith("(earlier messages left out)"))


class ChatSearchTest(Base):
    def setUp(self):
        super().setUp()
        state_db(self.home / "state.db", [
            ("a", "local", "user", "Can the backup run at night?", NOON),
            ("a", "local", "assistant", "Yes. " + "x" * 900 + " The BACKUP starts at three. " + "y" * 900, NOON + 1),
            ("a", "local", "user", "thanks, and now the printer", NOON + 2),
            ("a", "local", "assistant", "The printer is offline.", NOON + 3),
            ("b", "telegram", "assistant", "", NOON + 4),
            ("c", "telegram", "user", "[IMPORTANT: backup finished]", NOON + 5),
            ("d", "telegram", "user", "backup to the other server", NOON + 6),
            ("job", "cron", "user", "backup prompt", NOON + 7),
        ])

    def search(self, strict, loose=(), **over):
        def matching(home, query, skip, newest, by_user, any_word=False):
            return list(loose if any_word else strict)

        with mock.patch("afterthought_core.chats._matching", matching):
            return chats.search(self.home, "backup night", UTC.skip_sources, **over)

    def test_short_quotes_around_the_word_and_no_tool_calls(self):
        found = self.search([2, 5, 6, 7, 1])
        self.assertEqual([c["session_id"] for c in found], ["a", "d"])
        self.assertIn("BACKUP starts at three", found[0]["quotes"][0])
        self.assertLess(len(json.dumps(found)), 1200)

    def test_any_word_only_when_all_words_find_too_little(self):
        self.assertEqual([c["session_id"] for c in self.search([5], [7, 1])], ["d", "a"])
        self.assertEqual([c["session_id"] for c in self.search([7, 1], [4])], ["d", "a"])

    def test_read_one_chat(self):
        db = self.home / "state.db"
        self.assertIn("printer is offline", chats.read(db, "a", UTC.skip_sources).excerpt())
        about = chats.read(db, "d", UTC.skip_sources, "server").excerpt()
        self.assertEqual(about, "user: backup to the other server")
        self.assertIsNone(chats.read(db, "job", UTC.skip_sources), "a skipped source stays unread")
        self.assertIsNone(chats.read(db, "nope", UTC.skip_sources))

    def test_a_message_made_of_parts(self):
        parts = chats.JSON_MARK + json.dumps([{"type": "text", "text": "what is this?"}, {"type": "image_url"}])
        other = self.home / "parts.db"
        state_db(other, [("p", "local", "user", parts, NOON - 2 * HOUR)])
        self.assertEqual(chats.finished(other, {}, [], NOON, 20)[0].excerpt(), "user: what is this?")


class CheckTest(unittest.TestCase):
    def judge(self, claim, since):
        return check._judge(claim, since, date(2026, 12, 23))

    def test_new_needs_a_recent_date(self):
        self.assertEqual(self.judge("", ""), "")
        self.assertEqual(self.judge("runs again", "live"), "")
        self.assertEqual(self.judge("just released", "2026-12-20"), "")
        self.assertIn("dates from 2026-04-01", self.judge("now available", "2026-04-01"))
        self.assertIn("nothing you read shows when", self.judge("now available", ""))
        self.assertIn("nothing you read shows when", self.judge("now available", "recently"))

    def test_long_sources_keep_the_top_and_what_the_note_is_about(self):
        text = "Released in May.\n\n" + "\n\n".join(f"filler number {i} " + "z" * 700 for i in range(60))
        text += "\n\nThe Raspberry adapter needs firmware twelve."
        cut = check.passages(text, "Your Raspberry adapter needs new firmware")
        self.assertLessEqual(len(cut), check.SOURCE_CHARS + 500)
        self.assertIn("Released in May", cut)
        self.assertIn("firmware twelve", cut)
        self.assertEqual(check.passages("short", "x"), "short")

    def test_an_unusable_answer_is_no_verdict(self):
        for parsed in (None, {}, {"new_claim": 1, "new_since": "", "wrong_fact": ""}):
            llm = types.SimpleNamespace(complete_structured=lambda **_: types.SimpleNamespace(parsed=parsed, usage=None))
            with self.assertRaises(check.CheckFailed):
                check.problem(types.SimpleNamespace(llm=llm), "note", "memory", "text", [], date(2026, 12, 23))


class FindHindsightTest(Base):
    """Which server and bank are used, and what status says about it."""

    def connect(self, config=None, env=None, cfg=UTC):
        (self.home / "hindsight").mkdir(exist_ok=True)
        path = self.home / "hindsight" / "config.json"
        path.write_text(json.dumps(config)) if config is not None else path.unlink(missing_ok=True)
        with mock.patch("afterthought_core.hindsight._secret", lambda name: (env or {}).get(name, "")):
            return Hindsight.connect(cfg)

    def test_where_it_looks(self):
        self.assertIsNone(self.connect())
        cloud = self.connect({"mode": "cloud"})
        self.assertEqual((cloud.url, cloud.bank), ("https://api.hindsight.ai", "hermes"))
        own = self.connect({"mode": "local_external", "bank_id": "file"},
                           {"HINDSIGHT_API_URL": "https://h.example/", "HINDSIGHT_BANK_ID": "env"})
        self.assertEqual((own.url, own.bank), ("https://h.example", "env"))
        self.assertEqual(self.connect(env={"HINDSIGHT_API_KEY": "k"}).url, "https://api.hindsight.ai")
        named = self.connect({"mode": "local_embedded"}, cfg=Settings(hindsight_url="http://x:1", hindsight_bank="b"))
        self.assertEqual((named.url, named.bank, named.profile), ("http://x:1", "b", ""))

    def test_status_names_the_trouble(self):
        with mock.patch.object(Hindsight, "_call", side_effect=hindsight.Refused(401, "")):
            self.assertIn("check HINDSIGHT_API_KEY", Hindsight("https://h.example", "me").status())
        with mock.patch.object(Hindsight, "_call", return_value={"total": 12}):
            self.assertEqual(Hindsight("https://h.example", "me").status(), "Hindsight: https://h.example, bank me, 12 memories.")
        self.assertIn("No answer", Hindsight("http://127.0.0.1:9", "me").status())

    def test_embedded_daemon_is_started_by_a_run_and_never_by_status(self):
        running = []
        manager = types.SimpleNamespace(is_running=lambda p: bool(running), get_url=lambda p: "http://127.0.0.1:54321")
        package = types.SimpleNamespace(get_embed_manager=lambda: manager, __file__="/site/hindsight_embed/__init__.py")
        memory = self.connect({"mode": "local_embedded", "profile": "work"})
        with mock.patch.dict(sys.modules, hindsight_embed=package), mock.patch("subprocess.run") as start, \
                mock.patch.dict("os.environ", {"OPENAI_API_KEY": "secret", "HINDSIGHT_API_LLM_MODEL": "x"}):
            self.assertIn("Asleep", memory.status())
            start.assert_not_called()
            self.assertEqual(memory._daemon_url(start=True), "http://127.0.0.1:54321")
            self.assertEqual(start.call_args.args[0][-1], "work")
            self.assertEqual({"OPENAI_API_KEY", "HINDSIGHT_API_LLM_MODEL"} & set(start.call_args.kwargs["env"]), set())
        with mock.patch.dict(sys.modules, hindsight_embed=None):
            self.assertIn("package is missing", memory.status())
            self.assertEqual(memory.recall("anything"), [])


class WakeTest(Base):
    def setUp(self):
        super().setUp()
        self.db = state_db(self.home / "state.db", [("a", "local", "user", "hello there", NOON - 2 * HOUR)])

    def wake(self, now=NOON, cfg=UTC):
        return gate.wake_reason(self.store, self.db, cfg, now)

    def test_new_chat_then_nothing_then_idea(self):
        self.assertEqual(self.wake(), "follow_up")
        run = self.store.start_run("follow_up", {"a": 1}, NOON)
        self.assertIsNone(self.wake(NOON + 60), "a run is in flight")
        self.store.finish_run(run, "", [], NOON + 90)
        self.assertIsNone(self.wake(NOON + HOUR))
        self.assertEqual(self.wake(NOON + 4 * HOUR), "idea")
        self.store.set("idea_day", UTC.day(NOON))
        self.assertIsNone(self.wake(NOON + 4 * HOUR))

    def test_silent_at_night_when_paused_and_over_budget(self):
        self.assertIsNone(self.wake(NOON + 11 * HOUR))
        self.assertIsNone(self.wake(cfg=Settings(timezone="UTC", runs_per_day=0)))
        self.store.set("paused", True)
        self.assertIsNone(self.wake())

    def test_due_thread_wakes(self):
        self.store.mark_seen({"a": 1})
        self.assertIsNone(self.wake())
        self.store.write("INSERT INTO threads (title, check_at, created, updated) VALUES ('PR', ?, 1, 1)", NOON - 1)
        self.assertEqual(self.wake(), "follow_up")


class ObjectionTest(Base):
    def object(self, **over):
        draft = gate.Draft(**{
            "kind": "heads_up", "text": "Your domain example.org expires on 2 January, renewal is off.",
            "why_now": "ten days are left to renew it", "source": "memory", "topic": "example.org", **over,
        })
        return gate.objection(self.store, draft, {"memory", "https://a.example/x"}, NOON)

    def test_good_note_passes(self):
        self.assertIsNone(self.object())

    def test_needs_a_source_that_was_opened(self):
        self.assertIn("not read in this run", self.object(source="https://invented.example"))

    def test_rewording_is_a_repeat(self):
        self.queue("Renewal for the domain example.org is off, it expires on 2 January.", state="sent", sent_at=NOON - HOUR)
        self.assertIn("already said", self.object())

    def test_held_notes_do_not_count_as_said(self):
        self.queue("Your domain example.org expires on 2 January, renewal is off.", state="held")
        self.assertIsNone(self.object())

    def test_stop_and_mute(self):
        self.queue("Something else entirely about hosting", topic="Example.org", state="sent", sent_at=1, verdict="stop")
        self.assertIn("does not want", self.object())
        self.store.set("muted", ["renewal"])
        self.assertIn("muted", self.object())

    def test_one_idea_per_topic(self):
        self.queue("Use a wildcard record", kind="idea", topic="example.org", state="expired")
        self.assertIn("already was an idea", self.object(kind="idea"))
        self.assertIsNone(self.object())


class SpeakTest(Base):
    def next(self, now=NOON, active=0.0, cfg=UTC):
        return gate.next_note(self.store, cfg, now, active)

    def test_order_gap_and_daily_limit(self):
        idea = self.queue("Idea about something", kind="idea", at=NOON - 9000)
        urgent = self.queue()
        self.assertEqual(self.next()["id"], urgent)
        self.store.write("UPDATE notes SET state='sent', sent_at=? WHERE id=?", NOON, urgent)
        self.assertIsNone(self.next(NOON + HOUR))
        self.assertEqual(self.next(NOON + 2 * HOUR)["id"], idea)
        self.assertIsNone(self.next(NOON + 2 * HOUR, cfg=Settings(timezone="UTC", notes_per_day=1)))

    def test_waits_while_the_user_is_talking_but_not_forever(self):
        self.queue(at=NOON - 60)
        self.assertIsNone(self.next(active=NOON - 30))
        self.assertIsNotNone(self.next(NOON + 4 * HOUR, active=NOON + 4 * HOUR - 30))

    def test_a_chat_after_the_note_is_reviewed_first(self):
        self.queue(at=NOON - 2 * HOUR)
        talked = NOON - HOUR
        self.assertIsNone(self.next(active=talked))
        self.store.finish_run(self.store.start_run("idea", {}, NOON - 60), "", [], NOON)
        self.assertIsNone(self.next(active=talked), "an idea run does not read the chats")
        self.store.finish_run(self.store.start_run("follow_up", {}, NOON - 60), "", [], NOON)
        self.assertIsNotNone(self.next(active=talked))

    def test_quiet_hours_and_expiry(self):
        self.queue(expires_at=NOON + 12 * HOUR)
        self.assertIsNone(self.next(NOON + 11 * HOUR))
        self.assertIsNone(self.next(NOON + 21 * HOUR))
        self.assertEqual(self.store.one("SELECT state FROM notes")["state"], "expired")

    def test_five_ignored_notes_lower_the_limit(self):
        for i in range(5):
            self.queue(f"note {i}", state="sent", sent_at=NOON - (5 + i) * 86400)
        self.assertEqual(gate.daily_limit(self.store, UTC, NOON), 1)
        self.store.record_verdict(1, "used", "")
        self.assertEqual(gate.daily_limit(self.store, UTC, NOON), 3)


class ScriptTest(Base):
    """The real launchers, the way cron runs them."""

    def output(self, function, now=NOON):
        out = io.StringIO()
        with mock.patch("time.time", lambda: now), contextlib.redirect_stdout(out):
            function(self.home)
        return out.getvalue()

    def setUp(self):
        super().setUp()
        (settings.data_dir(self.home) / "settings.json").write_text('{"timezone": "UTC"}')

    def test_think_prints_the_gate_and_no_content(self):
        state_db(self.home / "state.db", [("a", "local", "user", "my secret plan", NOON - 2 * HOUR)])
        self.assertEqual(json.loads(self.output(ticks.think)), {"wakeAgent": True})
        self.assertEqual(self.store.get("next_mode"), "follow_up")

    def test_speak_sends_once_and_retries_one_failed_delivery(self):
        state_db(self.home / "state.db", [("a", "local", "user", "hi", NOON - 2 * HOUR)])
        self.queue(source="chat:a")
        first = self.output(ticks.speak)
        self.assertIn("runs out on Friday", first)
        self.assertIn("#1 · 💬 Title a", first)
        self.assertEqual(self.output(ticks.speak, NOON + 600), "")
        (self.home / "cron").mkdir()
        (self.home / "cron" / "jobs.json").write_text(json.dumps({"jobs": [{"name": JOB_SPEAK, "last_delivery_error": "x"}]}))
        self.assertIn("runs out on Friday", self.output(ticks.speak, NOON + 1200))
        self.assertEqual(self.output(ticks.speak, NOON + 1800), "", "one retry, not a loop")

    def test_own_trouble_is_logged_and_never_printed(self):
        self.queue()
        self.assertEqual(self.output(ticks.speak), "")  # there is no state.db
        self.assertEqual(json.loads(self.output(ticks.think)), {"wakeAgent": False})
        self.assertIn("OperationalError", (settings.data_dir(self.home) / "errors.log").read_text())


class FakeHindsight(http.server.BaseHTTPRequestHandler):
    calls: list[tuple] = []

    def _answer(self, body):
        type(self).calls.append((self.command, self.path, dict(self.headers), body))
        if "reflect" in self.path:
            reply = {"text": "Dentist on Thursday.", "abstained": False}
        elif self.path.endswith("/sessions/s1"):
            reply = {"thoughts": [{"seq": 1, "number": 7, "text": "old"}, {"seq": 2, "number": 8, "text": "late one"}]}
        elif "/sessions?" in self.path:
            reply = {"items": [{"session_id": "s1", "thought_count": 2, "acked_thought": 1},
                               {"session_id": "s2", "thought_count": 1, "acked_thought": 1}]}
        else:
            reply = {"results": [{"text": "a memory"}]}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._answer(None)

    def do_POST(self):
        self._answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def log_message(self, *args):
        pass


class RunTest(Base):
    """A whole run through the tool handlers."""

    def setUp(self):
        super().setUp()
        FakeHindsight.calls = []
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeHindsight)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.home / "hindsight").mkdir()
        (self.home / "hindsight" / "config.json").write_text(
            json.dumps({"mode": "local_external", "api_url": f"http://127.0.0.1:{server.server_port}", "bank_id": "me"}))
        import time
        state_db(self.home / "state.db", [("a", "local", "user", "key sk-123 is new", time.time() - 2 * HOUR)])
        self.job = types.SimpleNamespace(job_name=JOB_THINK, execution_id="e1")
        self.asked: list[str] = []
        self.answer = {"new_claim": "", "new_since": "", "wrong_fact": ""}
        self.ctx = types.SimpleNamespace(
            current_cron_execution=lambda: self.job, redact_text=lambda t, force: t.replace("sk-123", "[key]"),
            llm=types.SimpleNamespace(complete_structured=self.model))
        self.tools = tools.Tools(self.ctx)

    def model(self, *, input, **_):
        self.asked.append(input[0]["text"])
        if isinstance(self.answer, Exception):
            raise self.answer
        return types.SimpleNamespace(parsed=self.answer, usage=None)

    def call(self, name, **args):
        return json.loads(self.tools._run_handler(getattr(self.tools, name))(args))

    def test_follow_up_run(self):
        got = self.call("begin")
        self.assertIn("[key] is new", got["finished_chats"][0]["excerpt"])
        self.assertEqual(got["look_ahead"]["text"], "Dentist on Thursday.")
        self.assertEqual([t["ref"] for t in got["late_thoughts"]], ["thought:8"])
        agent = FakeHindsight.calls[0][2]["User-Agent"]
        self.assertTrue(agent.startswith("hermes-afterthought"), "Cloudflare refuses Python's default agent")

        thread = self.call("thread", title="Dentist appointment", check_at="2030-01-01T09:00", source="memory")
        self.assertEqual(thread["state"], "open")
        self.assertIn("already covers", self.call("thread", title="Appointment dentist")["error"])

        note = dict(kind="heads_up", text="Zahnarzt am Donnerstag, der Kalender ist da noch leer.", topic="Zahnarzt",
                    why_now="in zwei Tagen, nichts eingetragen")
        self.assertIn("not read", self.call("note", source="https://nope.example", **note)["held_back_because"])
        self.assertTrue(self.call("note", source="memory", **note)["queued"])
        self.assertTrue(self.call("note", source="chat:a", **{**note, "text": "Der neue Schlüssel fehlt noch im Backup-Skript.",
                                                              "topic": "Backup"})["queued"])
        self.call("done", summary="ok", considered=["dentist: sent"], withdraw=[3])
        self.assertEqual([n["id"] for n in self.store.notes(0, ("queued",))], [2])
        self.assertEqual(self.store.seen(), {"a": 1})
        self.assertIsNone(self.call("begin")["look_ahead"], "once a day")

    def test_idea_needs_an_opened_page(self):
        self.store.set("next_mode", "idea")
        self.assertIn("angle", self.call("begin"))
        page = json.dumps({"results": [{"url": "https://a.example/new/", "content": "text", "error": None},
                                       {"url": "https://b.example", "content": "", "error": "403"}]})
        self.tools.observe(tool_name="web_extract", args={"urls": []}, result=f"<untrusted>\n{page}\n</untrusted>")
        idea = dict(kind="idea", text="Version 5 can do this without the extra container.", topic="v5", why_now="released today")
        self.assertFalse(self.call("note", source="https://b.example", **idea)["queued"])
        self.assertTrue(self.call("note", source="https://a.example/new#top", **idea)["queued"])
        self.call("done", summary="one idea")
        self.assertEqual(self.store.get("idea_day"), settings.load().day(__import__("time").time()))

    def offer(self, **over):
        return self.call("note", **{
            "kind": "heads_up", "text": "The new key is not in the backup script yet.", "topic": "backup",
            "why_now": "changed today", "source": "chat:a", **over})

    def test_a_note_its_source_does_not_carry_is_held(self):
        self.call("begin")
        self.answer = {"new_claim": "", "new_since": "", "wrong_fact": "The chat says the key is in the script."}
        self.assertIn("says the key is in the script", self.offer()["held_back_because"])
        self.assertIn("key [key] is new", self.asked[0], "the check gets what the run read, redacted")
        self.answer = {"new_claim": "", "new_since": "", "wrong_fact": ""}
        self.assertTrue(self.offer()["queued"])

    def test_the_check_stops_asking_after_three_bad_notes(self):
        self.call("begin")
        self.answer = {"new_claim": "", "new_since": "", "wrong_fact": "No."}
        for _ in range(check.MAX_FAILED):
            self.assertFalse(self.offer()["queued"])
        self.assertIn("sends no more", self.offer()["held_back_because"])
        self.assertEqual(len(self.asked), check.MAX_FAILED)

    def test_a_check_that_cannot_run_holds_nothing_back_but_shows(self):
        self.call("begin")
        self.answer = RuntimeError("no credits")
        self.assertTrue(self.offer()["queued"])
        self.assertIn("no credits", self.store.get("check_error"))

    def test_the_check_can_be_turned_off(self):
        self.call("begin")
        self.answer = {"new_claim": "", "new_since": "", "wrong_fact": "No."}
        with mock.patch("afterthought_core.settings.load", lambda home=None: Settings(timezone="UTC", fact_check=False)):
            self.assertTrue(self.offer()["queued"])
        self.assertEqual(self.asked, [])

    def test_a_due_thread_is_checked_against_the_chat_it_came_from(self):
        self.store.mark_seen({"a": 1})
        self.store.write(
            "INSERT INTO threads (title, source, check_at, created, updated) VALUES ('Key', 'chat:a', 1, 1, 1)")
        self.store.write(
            "INSERT INTO threads (title, source, check_at, created, updated) VALUES ('Page', 'https://x.example', 1, 1, 1)")
        self.call("begin")
        self.assertTrue(self.offer()["queued"])
        self.assertIn("[key] is new", self.asked[0])
        self.assertIn("not opened in this run", self.offer(source="https://x.example", text="The page has moved to a new host.",
                                                             topic="page")["held_back_because"])

    def test_what_was_read_is_forgotten_after_the_run(self):
        self.call("begin")
        self.assertTrue(self.store.one("SELECT * FROM evidence WHERE text<>''"))
        self.call("done", summary="ok")
        self.assertIsNone(self.store.one("SELECT * FROM evidence WHERE text<>''"))

    def test_search_results_back_up_a_note_but_are_no_source(self):
        self.call("begin")
        self.tools.observe(tool_name="web_search", args={}, result="The backup script was released on 2026-04-01")
        self.assertIn("not read", self.offer(source="~searches")["held_back_because"])
        self.assertTrue(self.offer()["queued"])
        self.assertIn("2026-04-01", self.asked[0].split("<also_read>")[1])

    def test_without_hindsight(self):
        (self.home / "hindsight" / "config.json").unlink()
        got = self.call("begin")
        self.assertEqual([c["ref"] for c in got["finished_chats"]], ["chat:a"])
        self.assertEqual((got["look_ahead"], got["late_thoughts"]), (None, []))
        self.assertIn("afterthought_chats", self.call("memory", query="anything")["error"])
        note = dict(kind="heads_up", text="The new key is not in the backup script yet.", topic="backup", why_now="changed today")
        self.assertIn("not read", self.call("note", source="memory", **note)["held_back_because"])
        self.assertTrue(self.call("note", source="chat:a", **note)["queued"])
        self.call("done", summary="ok")

        self.store.set("next_mode", "idea")
        got = self.call("begin")
        self.assertIn("afterthought_chats", got["about_the_user"])
        self.assertEqual(got["busy_with"], ["Title a"])
        self.assertEqual(FakeHindsight.calls, [])

    def test_a_question_hindsight_cannot_finish_is_shown(self):
        call = Hindsight._call

        def slow(memory, method, path, *args):
            if "reflect" in path:
                raise hindsight.Refused(524, "")
            return call(memory, method, path, *args)

        with mock.patch.object(Hindsight, "_call", slow):
            self.assertIsNone(self.call("begin")["look_ahead"])
            self.assertIn("gave up waiting", self.store.get("memory_error"))
            self.call("done", summary="ok")
            self.store.set("next_mode", "idea")
            self.assertIn("afterthought_memory", self.call("begin")["about_the_user"])
        self.call("done", summary="ok")
        self.store.set("next_mode", "idea")
        self.assertIn("Dentist", self.call("begin")["about_the_user"])
        self.assertEqual(self.store.get("memory_error"), "")

    def test_two_runs_at_once_keep_their_sources_apart(self):
        self.store.set("next_mode", "idea")
        page = json.dumps({"results": [{"url": "https://a.example", "content": "text", "error": None}]})
        note = dict(kind="idea", text="Do this: see https://a.example/ for how.", topic="t", why_now="released today",
                    source="https://a.example")
        self.call("begin")
        self.tools.observe(tool_name="web_extract", args={}, result=page)
        first, self.job = self.job, types.SimpleNamespace(job_name=JOB_THINK, execution_id="e2")
        self.call("begin")
        self.assertFalse(self.call("note", **note)["queued"], "the second run never opened it")
        self.job = first
        self.assertTrue(self.call("note", **note)["queued"])
        self.assertEqual(self.store.notes(0)[0]["text"], "Do this: see  for how.")

    def test_a_run_can_only_read(self):
        self.assertIsNone(self.tools.guard(tool_name="web_search"))
        for name in ("terminal", "write_file", "mobile_reminder_create", "mcp__x__delete", "session_search"):
            self.assertEqual(self.tools.guard(tool_name=name)["action"], "block")
        for _ in range(tools.MAX_LOOKUPS):
            last = self.tools.guard(tool_name="web_extract")
        self.assertIn("No lookups left", last["message"])
        self.assertIsNone(self.tools.guard(tool_name="afterthought_done"))
        self.job = None  # any other session is left alone, and cannot use the run tools
        self.assertIsNone(self.tools.guard(tool_name="terminal"))
        self.assertIn("only works inside", self.call("begin")["error"])

    def test_a_run_always_ends_silently(self):
        self.assertEqual(self.tools.silence(response_text="ok", platform="cron"), "[SILENT]")
        self.job = types.SimpleNamespace(job_name="someone else's", execution_id="e9")
        self.assertIsNone(self.tools.silence(response_text="ok", platform="cron"))
        self.job = None
        self.assertIsNone(self.tools.silence(response_text="a normal reply"))

    def test_two_dead_runs_are_not_retried_forever(self):
        for _ in range(2):
            self.assertTrue(self.call("begin")["finished_chats"])
        self.assertEqual(self.call("begin")["finished_chats"], [])

    def test_reply_records_the_reaction(self):
        self.queue(state="sent", sent_at=1)
        got = json.loads(self.tools.reply({"number": 1, "verdict": "used", "reason": "renewed it"}))
        self.assertEqual(got["note"]["topic"], "certificate")
        self.assertIn("error", json.loads(self.tools.reply({"number": 9, "verdict": "used"})))


class CronTest(Base):
    def setUp(self):
        super().setUp()
        self.jobs: list[dict] = []
        self.ctx = types.SimpleNamespace(dispatch_tool=self.dispatch, has_plugin=lambda name: False)

    def dispatch(self, tool, args):
        self.assertEqual(tool, "cronjob_manage")
        args = dict(args)
        action, job_id = args.pop("action"), args.pop("job_id", None)
        if action == "list":
            return json.dumps({"success": True, "jobs": self.jobs})
        if action == "create":
            self.jobs.append({"job_id": str(len(self.jobs)), **args})
        elif action == "update":
            next(j for j in self.jobs if j["job_id"] == job_id).update(args)
        elif action == "remove":
            self.jobs = [j for j in self.jobs if j["job_id"] != job_id]
        return json.dumps({"success": True})

    def test_setup_twice_then_remove(self):
        self.jobs.append({"job_id": "x", "name": "someone else's"})
        commands = Commands(self.ctx)
        self.assertIn("Where should", commands.run(["setup"]))
        self.assertIn("telegram:1", commands.run(["setup"], here="telegram:1"))
        commands.run(["setup", "telegram:2"])
        self.assertEqual(len(self.jobs), 3)
        think, speak = (next(j for j in self.jobs if j["name"] == n) for n in (JOB_THINK, JOB_SPEAK))
        self.assertEqual((think["deliver"], speak["deliver"]), ("local", "telegram:2"))
        self.assertIn("no_mcp", think["enabled_toolsets"])
        self.assertEqual({think["failure_deliver"], speak["failure_deliver"]}, {"local"})
        self.assertIn("On. Notes go to telegram:2", commands.run([]))
        self.assertIn("Removed 2", commands.run(["remove"]))
        self.assertEqual([j["name"] for j in self.jobs], ["someone else's"])
        self.assertEqual(list((self.home / "scripts").iterdir()), [])

    def test_status_says_when_notes_go_out_unchecked(self):
        commands = Commands(self.ctx)
        commands.run(["setup", "telegram:1"])
        self.assertIn("Hindsight: not set up", commands.run([]))
        self.assertNotIn("source check", commands.run([]))
        with mock.patch.object(Hindsight, "connect", lambda cfg: types.SimpleNamespace(status=lambda: "Hindsight: ok")):
            self.assertNotIn("no answer", commands.run([]))
            self.store.set("memory_error", "HTTP 524")
            self.assertIn("got no answer: HTTP 524", commands.run([]))
        self.store.set("check_error", "no credits")
        self.assertIn("was not checked: no credits", commands.run([]))

    def test_a_database_from_0_1_gets_the_new_column(self):
        old = self.home / "old.db"
        with contextlib.closing(sqlite3.connect(old)) as db:
            db.execute("CREATE TABLE evidence (run_id INTEGER NOT NULL, ref TEXT NOT NULL, PRIMARY KEY (run_id, ref))")
            db.execute("INSERT INTO evidence VALUES (1, 'memory')")
            db.commit()
        store = Store(old)
        store.add_evidence(1, {"memory": "one"})
        store.add_evidence(1, {"memory": "two"})
        store.add_evidence(1, {"memory": "one"})
        self.assertEqual(Store(old).evidence_text(1, "memory").split(), ["one", "two"])

    def test_launcher_is_silent_once_the_plugin_is_gone(self):
        import subprocess
        script = self.home / "scripts" / "t.py"
        script.parent.mkdir()
        script.write_text(jobs.LAUNCHER.format(plugin="/does/not/exist", function="speak"))
        done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(done.stdout), {"wakeAgent": False})


class GithubTest(unittest.TestCase):
    def test_refuses_anything_but_a_ref(self):
        for ref in ("--help", "a/b; rm", "a/b#x", "../etc", "a"):
            self.assertIn("error", github.look(ref))


if __name__ == "__main__":
    unittest.main()
