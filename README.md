# Afterthought

Proactive notes for [Hermes Agent](https://hermes-agent.nousresearch.com). Your assistant keeps thinking after a chat has ended, and writes to you first when it found something worth your time.

> 💭 The old worker is running again: the health page reports a fresh heartbeat although we stopped it at 16:20. That makes two workers posting at once. Stop the old one again before you switch the DNS.
>
> #1 · https://example.org/api/health

That is the note from its first run on a real installation, translated and with the address replaced. Nobody had asked. It had read the chat about the migration, opened the health page to see whether the plan held, and it did not.

## What it does

**Follows up.** When a chat has gone quiet, it reads what is new and keeps a list of threads: a promise, a postponed decision, a pull request waiting for review, a date. When a thread is due it looks first (GitHub, the web, your earlier chats, your memory) and only then decides whether you need to hear about it.

**Has one idea a day.** It takes something you own, build or once wished for, researches it, and suggests one concrete step. The starting angle changes daily.

**Looks ahead.** With [Hindsight](https://hindsight.ai) connected, it asks once a day what is coming up in the next three days.

**Stays quiet otherwise.** Most runs end without a note, and it never writes about its own health.

Hindsight is optional. [What changes without it](#with-and-without-hindsight) is explained below.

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

## How it works

Two cron jobs do everything. `afterthought-think` decides what is worth saying, `afterthought-speak` decides when to say it.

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

### 1. A script checks whether there is anything to do

It runs at :07 and :37 and costs nothing. It wakes the model for one of these reasons:

- a chat with new messages from you has been quiet for 20 minutes
- a thread is due
- it is the first check of the day and Hindsight is connected (the look ahead)
- it is past 15:00, nothing else is waiting, and today's idea run has not happened yet

It does nothing in quiet hours, while another run is working, or after 12 runs in a day.

### 2. A run reads and looks things up

A follow-up run gets the new part of up to six finished chats, the due threads and the notes from the last three weeks with your reactions. On the very first run it looks back seven days. It can then make up to 25 lookups, updates its threads, and may offer a note.

An idea run gets the titles of your chats from the last two weeks, its earlier ideas with your reactions, and an angle for the day. It collects about five candidates, drops what you already have or turned down, and researches the best one or two.

### 3. Plain code checks the note

The model only offers a note. Code refuses it when the source was not opened in that same run, when it repeats a note from the last 45 days, when you muted the topic or answered `stop` to it, or when three notes are already waiting.

This proves that a source was read. It does not prove that the note understood it. On its second day it presented a tool as new that had been out for months, so check before you act on a note.

### 4. A second script sends it

One note at a time, at least 90 minutes apart and at most three a day. It waits while you are in a chat. If you have chatted since the note was written, a follow-up run looks at the note again first and can withdraw it. Notes expire after 36 hours. A failed delivery is retried once.

Five notes in a row without a reaction lower the limit to one a day.

## With and without Hindsight

| | With Hindsight | Without |
|---|---|---|
| Reads finished chats, keeps threads, follows up | yes | yes |
| One idea a day | starts from what Hindsight knows about you: projects, devices, wishes, habits | starts from your chat titles and searches your old chats |
| Look ahead, three days | yes | no |
| Picks up late [Thoughts](https://hindsight.ai/oss/blog/2026/12/22/thoughts) | yes, server 1.4 or newer | no |
| Looks things up during a run | long-term memory and old chats | old chats |

### With Hindsight

If you use the Hindsight memory plugin, there is usually nothing to set up. Afterthought reads the server address and the bank from `~/.hermes/hindsight/config.json` and the key from `HINDSIGHT_API_KEY`.

It does not warn you when it finds no Hindsight, it just works without. So look into that file once. It has to contain `"mode": "cloud"` or an `api_url`:

| Your setup | What to do |
|---|---|
| Hindsight Cloud | nothing |
| Own server, `api_url` is in the file | nothing |
| Own server, address only in `HINDSIGHT_API_URL` | set `hindsight_url` |
| Embedded mode (`local_embedded`) | not found on its own. You can point `hindsight_url` at the local daemon, but that is untested, and the daemon stops after five idle minutes by default |
| Several banks, a bank template, or `HINDSIGHT_BANK_ID` | set `hindsight_bank`. Afterthought reads one bank and only knows the `bank_id` from the file |

If Hindsight is down or slow, a run carries on without it. The look ahead can take a few minutes on a small server.

**Thoughts** is a separate feature of the Hindsight plugin. It speaks up *while* the agent works and talks to the agent. Afterthought works *between* chats and talks to you. A thought that was written after a chat had ended reaches nobody, so Afterthought picks it up. To turn Thoughts on you need a Hindsight 1.4 server, plugin version 2.1 or newer, and `"thoughts": true` in the same file.

### Without Hindsight

Nothing to set up. Your chats are all it knows, so:

- Ideas get better with more history. On a fresh Hermes with a handful of chats, expect weak ones, or turn them off with `idea_hour: -1` for the first weeks.
- Old chats you delete are gone for Afterthought too.
- Dates only come from chats it has read. There is no daily question about what is coming up.
- Idea runs may cost more, because it has to search your chats for what Hindsight would have told it.

This mode has had one follow-up run and one idea run on a copy of a real chat history. Both finished. The follow-up opened two threads and sent nothing, the idea run found an idea that had been put off for a month. It has not been in daily use yet.

## Settings

In the desktop app under **Settings → Plugins**, in a terminal with `hermes plugins config afterthought`, or one at a time:

```bash
hermes config set plugins.entries.afterthought.settings.quiet_start "22:30"
```

| Setting | Default | |
|---|---|---|
| `notes_per_day` | 3 | ideas count too |
| `gap_minutes` | 90 | shortest time between two notes |
| `quiet_start`, `quiet_end` | 22:00, 08:00 | nothing is sent and no model runs |
| `idea_hour` | 15 | ideas start from this hour, `-1` turns them off |
| `runs_per_day` | 12 | model runs, not notes |
| `settle_minutes` | 20 | how long a chat has to be quiet before it is read |
| `timezone` | Hermes' own | IANA name, for example `Europe/Berlin` |
| `skip_sources` | cron, subagent, oneshot, a2a, api_server, tool | kinds of sessions it never reads |
| `hindsight_url`, `hindsight_bank` | from the Hindsight plugin | see above |
| `gh_config_dir` | empty | only if `gh` is signed in with its own `GH_CONFIG_DIR` |
| `extra_tools` | empty | more tools a run may use |

Worth knowing before you change them:

- **Time zone.** Quiet hours, the daily limits and the idea hour all follow it. If your server runs on UTC and Hermes has no time zone set, set one here.
- **Idea hour.** It has to be outside quiet hours, or there will be no ideas.
- **Runs per day.** On a day with many chats, follow-ups can use up all runs before the idea gets its turn.
- **Extra tools.** This opens the read-only guard. Only add tools that cannot change anything.
- **Model.** Runs use the model your cron jobs use. To pin a cheaper one: `hermes cron edit <id> --model <model> --provider <provider>`.

## What it can and cannot do

A run gets web search, page reading, session search, read-only GitHub lookups through your `gh` CLI, Hindsight recall, and calendar and reminders if the Hermes mobile app shares them. Every other tool is blocked by a hook, including the tools of your MCP servers. It cannot write files, run commands or send anything except its note. It offers to do things, and you say yes in the chat.

Your data: chat excerpts go to the model your cron jobs use, after Hermes' secret redaction. Questions go to your Hindsight server. Web searches and the pages it opens can hint at what you are working on. As with any agent that reads the web and private data, a malicious page could try to steer a run; read-only tools and the lookup limit keep the damage small, but do not make it impossible.

Everything it remembers is in `~/.hermes/plugin-data/afterthought/data.db`.

**Cost.** Checks without news are free. A run sends its whole context again with every lookup, so the totals are larger than you might expect. Measured on one installation, with most of the input served from the prompt cache:

| Run | Input tokens, cached ones included | Not cached | Output |
|---|---|---|---|
| Quiet follow-up | 30,000 to 100,000 | 7,000 to 24,000 | up to 3,000 |
| Follow-up with research | 350,000 to 750,000 | 46,000 to 103,000 | 7,000 to 12,000 |
| Idea | 240,000 to 2.3 million | 47,000 to 234,000 | 10,000 to 27,000 |

The top idea figure is the run without Hindsight. With Hindsight, the look ahead and the idea run each add one reflect call on your Hindsight server. On a model without prompt caching you pay for all of the input. The biggest saving is `idea_hour: -1`, after that a lower `runs_per_day`.

## Uninstall

```bash
hermes afterthought remove
hermes plugins remove afterthought
```

## Troubleshooting

**No notes for days.** That can be normal. `/afterthought why` shows whether it ran and what it dropped. Script errors are in `plugin-data/afterthought/errors.log`.

**Hindsight behind Cloudflare.** Afterthought sends its own user agent. The Hindsight plugin (as of 2.1.2) does not on its sessions calls, and Cloudflare may answer those with `403`, error 1010. Thoughts then stay silent with only a warning in the log. Use a URL that does not pass through Cloudflare, or allow the client there.

**Plugin isolation.** With `plugins.isolation: host` there is no `hermes afterthought` in the terminal. The chat command works.

## Development

```bash
python -m unittest discover -s tests
hermes plugins validate .
```

## Star History

<a href="https://www.star-history.com/?repos=mrnutellakeks%2Fhermes-afterthought&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&legend=top-left" />
 </picture>
</a>

No dependencies beyond Hermes and the standard library. MIT license. Not affiliated with Hindsight or Nous Research.
