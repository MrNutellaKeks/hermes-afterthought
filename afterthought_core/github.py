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
LOGS, LOG_CHARS = 2, 3000
COMMENTS, COMMENT_CHARS = 4, 800
TROUBLE = (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired)
RUNNING = "checks running"
JOB = re.compile(r"/actions/runs/\d+/job/(\d+)")
# What gh may see of the environment: its own sign-in and the way to the network, none of Hermes' keys.
PASS_ON = (
    "PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
    "PROGRAMFILES", "PROGRAMDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
    "GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
)
FAILED = ("FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE")

ROLLUP = "commits(last:1){nodes{commit{statusCheckRollup{state contexts(first:50){nodes{...on CheckRun{name conclusion} ...on StatusContext{context state}}}}}}}"
PULLS = (
    "query{viewer{pullRequests(states:OPEN,first:30,orderBy:{field:UPDATED_AT,direction:DESC})"
    "{nodes{number title isDraft repository{nameWithOwner} " + ROLLUP + "}}}}"
)
ITEM = (
    "query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){issueOrPullRequest(number:$number)"
    "{...on Issue{state comments{totalCount}} "
    "...on PullRequest{state isDraft reviewDecision comments{totalCount} reviews{totalCount} " + ROLLUP + "}}}}"
)
RELEASE = "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){latestRelease{tagName}}}"


def installed() -> bool:
    return shutil.which("gh") is not None


def _run(args: list[str], config_dir: str) -> str:
    if not installed():
        raise RuntimeError("the gh command is not installed here")
    env = {k: v for k, v in os.environ.items() if k.upper() in PASS_ON} | {"GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    if config_dir:
        env["GH_CONFIG_DIR"] = config_dir
    done = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, env=env, check=False)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip()[:300] or f"gh exited with {done.returncode}")
    return done.stdout


def _gh(args: list[str], config_dir: str) -> Any:
    return json.loads(_run(args, config_dir) or "null")


def _query(query: str, config_dir: str, ref: str = "") -> dict[str, Any]:
    values: list[str] = []
    if ref:
        repo, number = REF.match(ref).groups()  # type: ignore[union-attr]
        owner, _, name = repo.partition("/")
        values = ["-f", f"owner={owner}", "-f", f"name={name}", *(["-F", f"number={number}"] if number else [])]
    return _gh(["api", "graphql", "-f", f"query={query}", *values], config_dir)["data"]


def look(ref: str, config_dir: str = "") -> dict[str, Any]:
    """The state of ``owner/repo`` or of one issue or pull request (``owner/repo#12``)."""
    match = REF.match(ref.strip().removeprefix("github:"))
    if not match:
        return {"error": "ref must look like owner/repo or owner/repo#12"}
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
    except TROUBLE as exc:
        return {"error": str(exc)}


def _releases(repo: str, config_dir: str) -> Any:
    found = _gh(["release", "list", "-R", repo, "--limit", "1", "--json", "name,tagName,publishedAt"], config_dir)
    return found[0] if found else None


def _item(repo: str, number: str, config_dir: str) -> dict[str, Any]:
    ref = f"github:{repo}#{number}"
    try:
        fields = "title,state,isDraft,mergeable,reviewDecision,statusCheckRollup,updatedAt,mergedAt,url,body,comments,reviews"
        item = _gh(["pr", "view", number, "-R", repo, "--json", fields], config_dir)
        checks = item.pop("statusCheckRollup") or []
        item["checks"] = [
            {"name": c.get("name") or c.get("context"), "result": c.get("conclusion") or c.get("state") or c.get("status")}
            for c in checks
        ]
        jobs = [m[1] for c in checks if c.get("conclusion") in FAILED and (m := JOB.search(str(c.get("detailsUrl"))))]
        if logs := [text for job in jobs[:LOGS] if (text := _log(repo, job, config_dir))]:
            item["failed_logs"] = logs
    except RuntimeError:  # not a pull request
        item = _gh(["issue", "view", number, "-R", repo, "--json", "title,state,updatedAt,closedAt,url,body,comments"], config_dir)
    said = [
        {"by": (c.get("author") or {}).get("login"), "at": c.get("createdAt") or c.get("submittedAt") or "", "text": str(c.get("body"))[:COMMENT_CHARS]}
        for c in [*(item.pop("comments", None) or []), *(item.pop("reviews", None) or [])] if c.get("body")
    ]
    item["last_comments"] = sorted(said, key=lambda c: c["at"])[-COMMENTS:]
    item["body"] = str(item.get("body") or "")[:CHARS]
    return {"ref": ref, **item}


def _log(repo: str, job: str, config_dir: str) -> str:
    """The end of what a failed job wrote, where the reason stands. Logs are deleted after a while."""
    try:
        lines = _run(["run", "view", "-R", repo, "--job", job, "--log-failed"], config_dir).splitlines()
    except TROUBLE:
        return ""
    lines = [re.sub(r"^\S+Z ", "", line.split("\t", 2)[-1]) for line in lines]
    last = max((i for i, line in enumerate(lines) if "##[error]" in line), default=len(lines) - 1)  # after it only cleaning up
    return "\n".join(lines[: last + 1])[-LOG_CHARS:]


# -- for the cron script, see watch.py and failures.py --------------------------


def _checks(item: dict[str, Any]) -> tuple[str, list[str]]:
    """How the checks of the newest commit stand, and the names of the failed ones."""
    commits = (item.get("commits") or {}).get("nodes") or [{}]
    rollup = (commits[0].get("commit") or {}).get("statusCheckRollup") or {}
    failed = [
        str(c.get("name") or c.get("context")) for c in (rollup.get("contexts") or {}).get("nodes") or []
        if (c.get("conclusion") or c.get("state")) in FAILED
    ]
    return str(rollup.get("state") or ""), failed


def failed_pulls(config_dir: str = "") -> list[dict[str, Any]]:
    """The user's open pull requests, drafts aside, whose checks are done and failed."""
    found = []
    for pull in _query(PULLS, config_dir)["viewer"]["pullRequests"]["nodes"]:
        state, failed = _checks(pull)
        if state in ("FAILURE", "ERROR") and not pull["isDraft"]:
            found.append({"ref": f"{pull['repository']['nameWithOwner']}#{pull['number']}", "title": pull["title"], "failed": failed or ["checks"]})
    return found


def state(ref: str, config_dir: str = "") -> str:
    """One line on where a pull request, an issue or a repository's releases stand. Another line means something happened."""
    if "#" not in ref:
        repo = _query(RELEASE, config_dir, ref)["repository"]
        return f"latest release {(repo['latestRelease'] or {}).get('tagName') or 'none'}"
    item = _query(ITEM, config_dir, ref)["repository"]["issueOrPullRequest"]
    parts = [str(item["state"]).lower()]
    if parts == ["open"]:
        words = {"SUCCESS": "checks passed", "FAILURE": "checks failed", "ERROR": "checks failed", "PENDING": RUNNING, "EXPECTED": RUNNING}
        parts += ["draft"] * bool(item.get("isDraft")) + [w for w in (words.get(_checks(item)[0]),) if w]
        parts += [str(item["reviewDecision"]).replace("_", " ").lower()] if item.get("reviewDecision") else []
    return ", ".join([*parts, f"{item['comments']['totalCount']} comments", *([f"{item['reviews']['totalCount']} reviews"] if "reviews" in item else [])])
