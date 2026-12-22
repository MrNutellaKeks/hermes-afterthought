"""The few Hindsight calls this plugin makes. Works without Hindsight: every call then returns nothing."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import settings
from .settings import Settings

logger = logging.getLogger(__name__)
CLOUD_URL = "https://api.hindsight.vectorize.io"
# Hosts behind Cloudflare refuse Python's default agent (403, error 1010).
USER_AGENT = "hermes-afterthought/0.1 (+https://github.com/MrNutellaKeks/hermes-afterthought)"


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
    url: str
    bank: str
    key: str = ""

    @classmethod
    def connect(cls, cfg: Settings, home: Path | None = None) -> "Hindsight | None":
        """The server the Hindsight memory plugin uses, unless the settings name another one."""
        try:
            raw = json.loads(((home or settings.hermes_home()) / "hindsight" / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if not raw and not cfg.hindsight_url:
            return None
        cloud = CLOUD_URL if raw.get("mode") == "cloud" else ""
        url = cfg.hindsight_url or str(raw.get("api_url") or "") or cloud
        bank = cfg.hindsight_bank or str(raw.get("bank_id") or "") or "hermes"
        return cls(url.rstrip("/"), bank, _secret("HINDSIGHT_API_KEY")) if url else None

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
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
            return ""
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
