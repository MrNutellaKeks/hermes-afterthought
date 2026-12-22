"""Afterthought: proactive notes between conversations. See README.md."""

from __future__ import annotations


def register(ctx) -> None:
    from .afterthought_core import settings
    from .afterthought_core.commands import Commands
    from .afterthought_core.tools import Tools

    Tools(ctx).register()
    commands = Commands(ctx)
    ctx.register_command(
        "afterthought", handler=commands.slash, description="Proactive notes: status, why, threads, setup, on, off",
        args_hint="[status|why|threads|now|on|off|setup]", busy_policy="dispatch",
    )
    ctx.register_cli_command(
        name="afterthought", help="Proactive notes between conversations", setup_fn=commands.argparse,
        handler_fn=commands.terminal,
    )
    settings.load()  # leaves a copy of the settings for the cron scripts
