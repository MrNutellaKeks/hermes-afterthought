"""The few Hindsight calls this plugin makes. Works without Hindsight: every call then returns nothing."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import VERSION, settings
from .settings import Settings

logger = logging.getLogger(__name__)
CLOUD_URL = "https://api.hindsight.ai"
LOCAL_URL = "http://localhost:8888"
# Hosts behind Cloudflare refuse Python's default agent (403, error 1010).
USER_AGENT = f"hermes-afterthought/{VERSION} (+https://github.com/MrNutellaKeks/hermes-afterthought)"

EMBEDDED = ("local", "local_embedded")
# Run in a process of its own: the daemon inherits the environment it is started from, and must not get Hermes' keys.
START_DAEMON = (
    "import sys; from hindsight_embed import get_embed_manager; "
    "sys.exit(0 if get_embed_manager().ensure_running({}, sys.argv[1]) else 1)"
)
PASS_ON = (
    "PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
)


def _secret(name: str) -> str:
    try:
        from agent.secret_scope import get_secret

        return get_secret(name, "") or ""
    except ImportError:
        return ""


class Refused(OSError):
    """The server answered with an error status."""

    def __init__(self, code: int, detail: str):
        super().__init__(f"HTTP {code} {detail}")
        self.code = code


@dataclass
class Hindsight:
    url: str  # empty in embedded mode until the daemon is up
    bank: str
    key: str = ""
    profile: str = ""  # embedded mode only
    error: str = ""  # why the last long question got no answer

    @classmethod
    def connect(cls, cfg: Settings, home: Path | None = None) -> "Hindsight | None":
        """The server the Hindsight memory plugin uses, unless the settings name another one."""
        if not cfg.hindsight:
            return None
        try:
            raw = json.loads(((home or settings.hermes_home()) / "hindsight" / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        # The same order the memory plugin goes by.
        mode = str(raw.get("mode") or _secret("HINDSIGHT_MODE"))
        named = str(raw.get("api_url") or _secret("HINDSIGHT_API_URL"))
        key = _secret("HINDSIGHT_API_KEY")
        if not (raw or mode or named or key or cfg.hindsight_url):
            return None
        bank = cfg.hindsight_bank or _secret("HINDSIGHT_BANK_ID") or str(raw.get("bank_id") or "") or "hermes"
        if mode in EMBEDDED and not cfg.hindsight_url:
            return cls("", bank, key, str(raw.get("profile") or "hermes"))
        url = cfg.hindsight_url or named or (LOCAL_URL if mode == "local_external" else CLOUD_URL)
        return cls(url.rstrip("/"), bank, key)

    def _daemon_url(self, start: bool) -> str:
        """Where the embedded daemon listens, or "" while it sleeps. It stops by itself after a few idle minutes."""
        try:
            import hindsight_embed
        except ImportError:
            raise OSError("the hindsight_embed package is missing, which the Hindsight plugin installs") from None
        manager = hindsight_embed.get_embed_manager()
        if not manager.is_running(self.profile):
            if not start:
                return ""
            env = {k: v for k, v in os.environ.items() if k.upper() in PASS_ON or k.startswith("HINDSIGHT_EMBED_")}
            env["PYTHONPATH"] = str(Path(hindsight_embed.__file__).resolve().parents[1])
            try:
                subprocess.run([sys.executable, "-c", START_DAEMON, self.profile], env=env, timeout=240, check=True, capture_output=True)
            except subprocess.SubprocessError as exc:
                raise OSError(f"the embedded daemon did not start: {type(exc).__name__}") from None
        return str(manager.get_url(self.profile))

    def status(self) -> str:
        """One line for people: what was found, and whether it answers."""
        where = f"{self.url or f'embedded, profile {self.profile}'}, bank {self.bank}"
        try:
            if not self.url and not (url := self._daemon_url(start=False)):
                return f"Hindsight: {where}. Asleep, a run starts it when needed."
            self.url = self.url or url
            total = self._call("GET", "/memories/list?limit=1", timeout=10).get("total")
        except Refused as exc:
            hint = {401: "check HINDSIGHT_API_KEY", 403: "check HINDSIGHT_API_KEY", 404: "there is no such bank"}.get(exc.code, "")
            return f"Hindsight: {where}. It refuses: HTTP {exc.code}{f', {hint}' if hint else ''}. Runs go on without it."
        except (OSError, ValueError) as exc:
            return f"Hindsight: {where}. No answer: {exc}. Runs go on without it."
        return f"Hindsight: {where}, {total} memories."

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
        self.url = self.url or self._daemon_url(start=True)
        request = urllib.request.Request(
            f"{self.url}/v1/default/banks/{quote(self.bank, safe='')}{path}",
            data=None if body is None else json.dumps(body).encode(),
            method=method,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        if self.key:
            request.add_unredirected_header("Authorization", f"Bearer {self.key}")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                raise Refused(exc.code, exc.read()[:200].decode(errors="replace")) from None

    def reflect(self, question: str, timeout: float = 240) -> str:
        """Hindsight's answer, or "" when memory holds nothing that answers it."""
        try:
            reply = self._call(
                "POST", "/reflect", {"query": question, "budget": "low", "max_tokens": 1200, "abstain": True}, timeout
            )
        except (OSError, ValueError) as exc:
            logger.warning("afterthought: Hindsight reflect failed: %s", exc)
            self.error = str(exc)[:200]
            if isinstance(exc, Refused) and exc.code in (504, 524):
                self.error = f"HTTP {exc.code}, a proxy in front of the server gave up waiting"
            return ""
        self.error = ""
        return "" if reply.get("abstained") else str(reply.get("text") or "").strip()

    def recall(self, query: str, limit: int = 8) -> list[str]:
        try:
            reply = self._call("POST", "/memories/recall", {"query": query, "budget": "low", "max_tokens": 1500}, 45)
        except (OSError, ValueError) as exc:
            logger.warning("afterthought: Hindsight recall failed: %s", exc)
            return []
        return [str(r["text"]) for r in reply.get("results") or [] if r.get("text")][:limit]

    def late_thoughts(self, known: set[int]) -> list[dict[str, Any]]:
        """Thoughts Hindsight wrote after a chat had ended, so no agent ever got them."""
        found: list[dict[str, Any]] = []
        try:
            sessions = self._call("GET", "/sessions?limit=15").get("items") or []
            for s in sessions:
                if int(s.get("thought_count") or 0) <= int(s.get("acked_thought") or 0):
                    continue
                detail = self._call("GET", f"/sessions/{quote(s['session_id'], safe='')}")
                found += [
                    {"number": t["number"], "session_id": s["session_id"], "text": t["text"]}
                    for t in detail.get("thoughts") or []
                    if t["seq"] > int(s.get("acked_thought") or 0) and t["number"] not in known
                ]
        except Refused as exc:
            if exc.code != 404:  # 404: a server without sessions
                logger.warning("afterthought: Hindsight sessions failed: %s", exc)
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("afterthought: Hindsight sessions failed: %s", exc)
        return found[:5]
