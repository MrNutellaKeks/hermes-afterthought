# Afterthought

Proactive notes for [Hermes Agent](https://hermes-agent.nousresearch.com). Your assistant keeps thinking after a chat has ended, and writes to you first when it found something worth your time.

> 💭 The old worker is running again: the health page reports a fresh heartbeat although we stopped it at 16:20. That makes two workers posting at once. Stop the old one again before you switch the DNS.
>
> #1 · https://example.org/api/health

That is the note from its first run on a real installation, translated and with the address replaced. Nobody had asked. It had read the chat about the migration, opened the health page to see whether the plan held, and it did not.

## What it does

**Follows up.** When a chat has gone quiet, it reads what is new and keeps a list of threads: a promise, a postponed decision, a pull request waiting for review, a date. When a thread is due it looks first (GitHub, the web, your earlier chats, your memory) and only then decides whether you need to hear about it.

**Looks ahead.** Once a day it asks your [Hindsight](https://hindsight.ai) memory what is coming up in the next three days.

**Has one idea a day.** It takes something you own, build or once wished for, researches it, and suggests one concrete step. The starting angle changes daily.

**Stays quiet otherwise.** Most runs end without a note. It never reports on its own health.

## How it relates to Hindsight Thoughts

[Thoughts](https://hindsight.ai/oss/blog/2026/12/22/thoughts) speaks up *while* the agent works. Afterthought works *between* conversations, and speaks to you instead of the agent. They fit together: a thought that Hindsight wrote after a chat had already ended reaches nobody, so Afterthought picks it up.

Thoughts itself is part of the Hindsight plugin, not of this one. To turn it on you need a Hindsight 1.4 server, plugin version 2.1 or newer, and `"thoughts": true` in `~/.hermes/hindsight/config.json`.

Afterthought also works without Hindsight. It then relies on your chats alone and skips the daily look ahead.

## Install

You need Hermes 1.0 or newer with a messaging platform connected.

```bash
hermes plugins install MrNutellaKeks/hermes-afterthought --enable
```

Then, in the chat where you want to get the notes:

```
/afterthought setup
```

From a terminal, name the chat: `hermes afterthought setup telegram:12345`.

Nothing runs before setup. Setup creates two cron jobs, `afterthought-think` and `afterthought-speak`.

## Use

Answer a note as you would answer a person. The assistant has the note in its context, helps you with it, and records your reaction. Topics you turn down stay away.

| Command | |
|---|---|
| `/afterthought` | what it is doing |
| `/afterthought why` | the last runs: what it considered, what it held back and why |
| `/afterthought threads` | what it keeps an eye on |
| `/afterthought now`, `now idea` | run right away |
| `/afterthought off`, `on` | pause, resume |
| `/afterthought mute <topic>` | no notes about this |
| `/afterthought 12 stop` | react to note 12: `used`, `known`, `outdated`, `stop` |

Settings are under **Settings → Plugins** in the desktop app, or in `hermes plugins config afterthought`: notes per day (3), minutes between notes (90), quiet hours (22:00 to 08:00), the hour ideas start (15), model runs per day (12).

## How a note gets through

A model writes the notes, plain code decides about them.

```
every 30 min   anything new, due, or time for an idea?     no model, no cost
      │ yes
      ▼
   a run       reads, looks things up, offers a note       your cron model
      │
      ▼
   checks      backed by a source this run really opened?
      │        already said, reworded, muted, turned down before?
      ▼
every 10 min   quiet hours, daily limit, gap, are you mid-chat?
      │        have you talked since? then a run reviews the note first
      ▼
   your chat
```

- **Sources are checked, not trusted.** A note must name a page, chat, repository or memory that was opened in the same run. An invented link is refused.
- **Five notes in a row without a reaction** lower the limit to one a day.
- **A failed delivery** is retried once.

## What it can and cannot do

A run gets web search, page reading, session search, read-only GitHub lookups through your `gh` CLI, Hindsight recall, and calendar and reminders if the Hermes mobile app shares them. Every other tool is blocked by a hook, including the tools of your MCP servers. It cannot write files, run commands or send anything except its note. It offers to do things, and you say yes in the chat.

Your data: chat excerpts go to the model your cron jobs use, after Hermes' secret redaction. Questions go to your Hindsight server. Web searches and the pages it opens can hint at what you are working on. As with any agent that reads the web and private data, a malicious page could try to steer a run; read-only tools and the lookup limit keep the damage small, but do not make it impossible.

Everything it remembers is in `~/.hermes/plugin-data/afterthought/data.db`.

**Cost.** Ticks without news are free. The first runs on a real installation used about 50,000 input and 10,000 output tokens each, one thorough idea run twice that. The daily look ahead and the idea run each add one Hindsight reflect call. To use a cheaper model, pin one on the job: `hermes cron edit <id> --model <model> --provider <provider>`.

## Uninstall

```bash
hermes afterthought remove
hermes plugins remove afterthought
```

## Troubleshooting

**No notes for days.** `/afterthought why` shows whether it ran and what it dropped. Script errors are in `plugin-data/afterthought/errors.log`.

**Hindsight behind Cloudflare.** Afterthought sends its own user agent. The Hindsight plugin (as of 2.1.2) does not on its sessions calls, and Cloudflare may answer those with `403`, error 1010. Thoughts then stay silent with only a warning in the log. Use a URL that does not pass through Cloudflare, or allow the client there.

**Plugin isolation.** With `plugins.isolation: host` there is no `hermes afterthought` in the terminal. The chat command works.

## Development

```bash
python -m unittest discover -s tests
hermes plugins validate .
```

No dependencies beyond Hermes and the standard library. MIT license. Not affiliated with Hindsight or Nous Research.
