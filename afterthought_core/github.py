"""Look at GitHub through the user's gh CLI. Fixed read-only commands, no shell."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from typing import Any

REF = re.compile(r"^([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+)(?:#(\d+))?$")
CHARS = 4000


def _gh(args: list[str], config_dir: str) -> Any:
    env = dict(os.environ, GH_PROMPT_DISABLED="1", NO_COLOR="1")
    if config_dir:
        env["GH_CONFIG_DIR"] = config_dir
    done = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=40, env=env, check=False)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip()[:300] or f"gh exited with {done.returncode}")
    return json.loads(done.stdout or "null")


def look(ref: str, config_dir: str = "") -> dict[str, Any]:
    """The state of ``owner/repo`` or of one issue or pull request (``owner/repo#12``)."""
    match = REF.match(ref.strip())
    if not match:
        return {"error": "ref must look like owner/repo or owner/repo#12"}
    if shutil.which("gh") is None:
        return {"error": "the gh command is not installed here"}
    repo, number = match.groups()
    try:
        if number:
            return _item(repo, number, config_dir)
        fields = "number,title,state,isDraft,mergeable,updatedAt,url"
        return {
            "ref": f"github:{repo}",
            "open_pull_requests": _gh(["pr", "list", "-R", repo, "--limit", "10", "--json", fields], config_dir),
            "open_issues": _gh(
                ["issue", "list", "-R", repo, "--limit", "10", "--json", "number,title,updatedAt,url"], config_dir
            ),
            "latest_release": _releases(repo, config_dir),
            "last_runs": _gh(
                ["run", "list", "-R", repo, "--limit", "5", "--json", "workflowName,headBranch,status,conclusion,createdAt"],
                config_dir,
            ),
        }
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def _releases(repo: str, config_dir: str) -> Any:
    found = _gh(["release", "list", "-R", repo, "--limit", "1", "--json", "name,tagName,publishedAt"], config_dir)
    return found[0] if found else None


def _item(repo: str, number: str, config_dir: str) -> dict[str, Any]:
    ref = f"github:{repo}#{number}"
    try:
        fields = "title,state,isDraft,mergeable,reviewDecision,statusCheckRollup,updatedAt,mergedAt,url,body"
        item = _gh(["pr", "view", number, "-R", repo, "--json", fields], config_dir)
        item["checks"] = [
            {"name": c.get("name") or c.get("context"), "result": c.get("conclusion") or c.get("state") or c.get("status")}
            for c in item.pop("statusCheckRollup") or []
        ]
    except RuntimeError:  # not a pull request
        item = _gh(["issue", "view", number, "-R", repo, "--json", "title,state,updatedAt,closedAt,url,body"], config_dir)
    item["body"] = str(item.get("body") or "")[:CHARS]
    return {"ref": ref, **item}
