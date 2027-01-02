"""The two cron jobs: one thinks, one speaks. Created by setup, removed by remove, never on their own."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from . import JOB_SPEAK, JOB_THINK, MOBILE_PLUGIN, brief, settings
from .tools import RUN_TOOLSET

LAUNCHER = '''"""Started by cron. Written by the afterthought plugin; `hermes afterthought remove` deletes it."""
import json
import sys
from pathlib import Path

PLUGIN = Path({plugin!r})
if not (PLUGIN / "afterthought_core" / "ticks.py").is_file():
    print(json.dumps({{"wakeAgent": False}}))  # plugin uninstalled: stay silent
    raise SystemExit
sys.path.insert(0, str(PLUGIN))
from afterthought_core import ticks

ticks.{function}(Path({home!r}))
'''
SCRIPTS = {JOB_THINK: ("afterthought_think.py", "think"), JOB_SPEAK: ("afterthought_speak.py", "speak")}


class JobError(RuntimeError):
    pass


def _dispatch(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    reply = ctx.dispatch_tool("cronjob_manage", args)
    return json.loads(reply) if isinstance(reply, str) else reply


def _cron(ctx: Any, **args: Any) -> dict[str, Any]:
    data = _dispatch(ctx, args)
    if "Unknown tool" in str(data.get("error")):
        # `hermes afterthought` runs outside the gateway, where Hermes has not loaded its own tools.
        from tools.registry import discover_builtin_tools

        discover_builtin_tools()
        data = _dispatch(ctx, args)
    if not isinstance(data, dict) or data.get("error") or data.get("success") is False:
        raise JobError(str((data or {}).get("error") or data))
    return data


def find(ctx: Any) -> dict[str, dict[str, Any]]:
    """This plugin's jobs by name."""
    return {j["name"]: j for j in _cron(ctx, action="list").get("jobs") or [] if j.get("name") in SCRIPTS}


def setup(ctx: Any, deliver: str) -> None:
    """Create or update both jobs. Safe to run again, for example to change where notes go."""
    home, cfg = settings.hermes_home(), settings.load()
    scripts = home / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    plugin = str(Path(__file__).resolve().parents[1])
    for file, function in SCRIPTS.values():
        # The home is written in: cron follows links before it starts a script, so with a linked scripts folder the
        # script's own path leads elsewhere, and HERMES_HOME is not always set.
        launcher = LAUNCHER.format(plugin=plugin, function=function, home=str(home.absolute()))
        (scripts / file).write_text(launcher, encoding="utf-8")

    # no_mcp: without it cron adds every MCP server, and those can write.
    toolsets = ["web", RUN_TOOLSET, "no_mcp"]
    if ctx.has_plugin(MOBILE_PLUGIN):
        toolsets.append("mobile_device")
    wanted = {
        JOB_THINK: {
            "schedule": cfg.think_schedule, "prompt": brief.JOB_PROMPT, "deliver": "local", "enabled_toolsets": toolsets,
        },
        JOB_SPEAK: {
            "schedule": cfg.speak_schedule, "prompt": "Sends the next afterthought note.", "deliver": deliver,
            "no_agent": True, "wrap_response": "off", "attach_to_session": True,
        },
    }
    existing = find(ctx)
    for name, job in wanted.items():
        # A note about this plugin's own trouble is never worth a message: failures stay in the cron log.
        job |= {"name": name, "script": SCRIPTS[name][0], "failure_deliver": "local", "catch_up": False}
        if name in existing:
            _cron(ctx, action="update", job_id=existing[name]["job_id"], **job)
        else:
            _cron(ctx, action="create", **job)


def run_now(ctx: Any, *, terminal: bool = False) -> None:
    job = find(ctx).get(JOB_THINK)
    if job is None:
        raise JobError("not set up yet")
    if terminal:  # the tool runs a job inside the calling process, and this one is about to end
        from hermes_cli.chat_launch import hermes_command

        command = hermes_command(["cron", "run", job["job_id"]])
        # Docker installs keep the launcher at /opt/hermes/bin/hermes, not <root>/.hermes/bin/hermes;
        # fall back to the hermes executable on PATH (local fix 02/01/2027).
        if not os.path.exists(command[0]):
            import shutil

            command[0] = shutil.which("hermes") or command[0]
        subprocess.run(command, check=False)
    else:
        _cron(ctx, action="run", job_id=job["job_id"])


def remove(ctx: Any) -> int:
    """Delete both jobs and their scripts. Threads and notes stay in plugin-data."""
    jobs = find(ctx)
    for job in jobs.values():
        _cron(ctx, action="remove", job_id=job["job_id"])
    for file, _ in SCRIPTS.values():
        (settings.hermes_home() / "scripts" / file).unlink(missing_ok=True)
    return len(jobs)
