# Afterthought

Proactive notes for [Hermes Agent](https://hermes-agent.nousresearch.com). Your assistant keeps thinking after a chat has ended, and writes to you first when it found something worth your time.

![A chat about a domain ends. Three days later the assistant looks at the registry on its own and writes that the domain still has not been renewed.](docs/demo.gif)

*A demo with made-up data, laid out by hand. The note itself is formatted by the plugin.*

This one is real. It is the note from its first run, translated and with the address replaced:

> 💭 The old worker is running again: the health page reports a fresh heartbeat although we stopped it at 16:20. That makes two workers posting at once. Stop the old one again before you switch the DNS.
>
> #1 · https://example.org/api/health

Nobody had asked. It had read the chat about the migration, opened the health page to see whether the plan held, and it did not.

## What it does

**Follows up.** When a chat has gone quiet, it reads what is new and keeps a list of threads: a promise, a postponed decision, a pull request waiting for review, a date. When a thread is due it looks first (GitHub, the web, your earlier chats, your memory) and only then decides whether you need to hear about it.

**Watches your mail and calendar, if you let it.** It sees who wrote and the subject of new mail in Gmail, opens the few that matter, and connects them with your calendar and your chats. Off until you set it up.

**Has one idea a day.** It takes something you own, build or once wished for, researches it, and suggests one concrete step. The starting angle changes daily.

**Looks ahead.** With [Hindsight](https://hindsight.ai) connected, it asks once a day what is coming up in the next three days.

**Checks itself.** Before a note is sent, a second model call compares it with the source it names. If the source says something else, or if something old is presented as new, the note is held back.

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

Nothing runs before setup. Setup creates two cron jobs, `afterthought-think` and `afterthought-speak`, and tells you whether it found Hindsight.

**After an update** run setup once more, with the same target as before.

## Use

Answer a note as you would answer a person. The assistant has the note in its context, helps you with it, and records your reaction. Topics you turn down stay away.

| Command | |
|---|---|
| `/afterthought` | what it is doing, and whether Hindsight answers |
| `/afterthought why` | the last runs: what it considered, what it held back and why |
| `/afterthought threads` | what it keeps an eye on |
| `/afterthought now`, `now idea` | run right away |
| `/afterthought google` | how to connect Gmail and Google Calendar, and whether they answer |
| `/afterthought off`, `on` | pause, resume |
| `/afterthought mute <topic>` | no notes about this |
| `/afterthought 12 stop` | react to note 12: `used`, `known`, `outdated`, `stop` |

![The answer to /afterthought why lists the last runs, the ideas they dropped, and a note that was held back because its source was too old.](docs/why.png)

*Made-up data again, printed by the real command.*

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
      │        does that source really say so?               one small call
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
- it is the first check of the day and Hindsight or a calendar is connected (the look ahead)
- new mail has arrived that is not a newsletter, and the last look was at least three hours ago
- it is past 15:00, nothing else is waiting, and today's idea runs are not done yet

It does nothing in quiet hours, while another run is working, or after 12 runs in a day.

### 2. A run reads and looks things up

A follow-up run gets the new part of up to six finished chats, the due threads and the notes from the last three weeks with your reactions. On the very first run it looks back seven days. It can then make up to 25 lookups, updates its threads, and may offer a note.

An idea run gets the titles of your chats from the last two weeks, its earlier ideas with your reactions, and an angle for the day. It collects about five candidates, drops what you already have or turned down, and researches the best one or two.

Old chats are searched with a small search of its own. Hermes' `session_search` returns whole stretches of a chat, tool calls included, which was most of what a run had to read. This one returns up to six chats with one or two short quotes each, and a run can open the one it needs. Replaying 32 real searches, the results shrank from 559,000 to 88,000 characters.

### 3. The note is checked

The model only offers a note. Plain code refuses it when the source was not opened in that same run, when it repeats a note from the last 45 days, when you muted the topic or answered `stop` to it, or when three notes are already waiting.

That proves a source was read, not that the note got it right. On its second day it presented a tool as new that had been out for months. So a note that passes goes to a second, small model call. It sees only the note, the source and a few passages of what else was read, and answers three questions: what does the note present as new, which date do the texts give for that, and which statement do they not support? Code draws the conclusion: no date, or one older than 30 days, and the note is held back. The run gets the reason and may correct the note. After three failed notes a run sends no more.

In a test with five real notes and three written for it, three tries each, it was right 24 out of 24 times, and it caught the note from day two every time. That is a small test on one model, and I tuned the questions on these same notes. It cannot catch what the source itself gets wrong, and it does not judge what a note says about you. If the check itself cannot run, the note goes out unchecked and `/afterthought` says so.

`fact_check: false` turns it off.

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

`/afterthought` shows what it found and whether it answers:

```
Hindsight: https://hindsight.example.org, bank me, 8174 memories.
```

If the number is 0 or the bank is not yours, set `hindsight_bank`. It also tells you when the last long question got no answer. Those questions make the look ahead and give ideas their starting point, and they are slow: on a small server with 8,000 memories one took over two minutes.

| Your setup | What to do |
|---|---|
| Hindsight Cloud | nothing |
| Own server, address in the file or in `HINDSIGHT_API_URL` | nothing |
| Embedded mode (`local_embedded`) | nothing. The daemon stops when idle, so a run starts it again when it needs it. New in 0.2 and so far only tested against a stand-in, not a real daemon: please report how it goes |
| Several banks or a bank template | set `hindsight_bank`. Afterthought reads one bank |

If Hindsight is down or takes longer than four minutes, a run carries on without it.

**Thoughts** is a separate feature of the Hindsight plugin. It speaks up *while* the agent works and talks to the agent. Afterthought works *between* chats and talks to you. A thought that was written after a chat had ended reaches nobody, so Afterthought picks it up. To turn Thoughts on you need a Hindsight 1.4 server, plugin version 2.1 or newer, and `"thoughts": true` in the same file.

### Without Hindsight

Nothing to set up. Your chats are all it knows, so:

- Ideas get better with more history. On a fresh Hermes with a handful of chats, expect weak ones, or turn them off with `idea_hour: -1` for the first weeks.
- Old chats you delete are gone for Afterthought too.
- Dates only come from chats it has read. There is no daily question about what is coming up.
- Idea runs may cost more, because it has to search your chats for what Hindsight would have told it.

This mode has only had one follow-up run and one idea run, on a copy of a real chat history and with version 0.1. Both finished. It has not been in daily use yet.

## Gmail and Google Calendar

Both go through `gwscli`, Google's own command line, which keeps the sign-in. Afterthought never sees a password or a token. Google [asks AI agents](https://developers.google.com/workspace/guides/quota-usage-tiers) to use it or its MCP servers instead of the plain APIs from February 2027.

On the machine Hermes runs on, as the same user:

1. [Install gwscli](https://developers.google.com/workspace/guides/workspace-cli#install).
2. Open Google's [personal setup page](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true), create the client and download its JSON file. It only works for the Google account you create it with.
3. `gwscli auth setup --oauth_client_file=<that file>`
4. `gwscli auth login gmail calendar --bundle=readonly`
5. Turn on `gmail` and `google_calendar` in the settings. `/afterthought google` tells you whether both answer.

**Hermes on a server?** The sign-in ends on a page at `http://127.0.0.1:<port>/`, which your own browser cannot open. Leave `gwscli auth login` running, copy that address from the browser and fetch it on the server: `curl '<address>'`.

What happens then:

- Once an hour the free script counts new mail. No model is involved. What Gmail sorts under Promotions, Social or Forums does not count.
- A run sees sender, subject and date of up to 25 new mails, and opens single ones when the subject calls for it. The first run of a day also gets the next three days of your calendars.
- Afterthought only runs four commands: search mail, read a mail, list calendars, list events. With `--bundle=readonly` the sign-in could not change anything either. Nothing is marked as read, moved, deleted or sent.
- Links and login codes are taken out, attachments are listed by name. Mails about verification codes and password resets are left out entirely, as far as an English and German word list can tell.
- Senders, subjects, opened mails and calendar entries go to the model your cron jobs use. If you do not want that, leave this off.
- A note about a mail stays in `data.db`, and when you talk about it, in that chat. If a memory plugin stores your chats, it is there too. Google's [terms for AI tools](https://workspace.google.com/terms/ai-tools), in force from February 2027, limit how long such data may be kept, and want it deleted once you disconnect.

**Mail from strangers.** Anyone can write to you, also with text that is meant for the assistant. Once a run has seen mail or calendar entries, it can only open pages that a search returned word for word, or sites that you named in a chat. So a mail cannot make it open an address with your data in it.

This is new in 0.3. Reading was tested with one real account, and a whole run with made-up mail. It has not been in daily use yet.

## Calendar and reminders on the phone

The Hermes mobile app can share these, so any calendar on the phone works, whether iCloud, Google or work.

1. Pair the app with your Hermes.
2. In the app: **Settings → Device Access**, choose the agent, then share the calendars you want and Reminders. Reminders only exist on the iPhone.
3. Run `/afterthought setup` once more if you installed the app after Afterthought.

The first run of a day asks the phone for the next three days. A sleeping phone gets up to 40 seconds to answer. If it does not, that day goes on without it, and `/afterthought` says so. `calendar: false` turns it off.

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
| `ideas_per_day` | 1 | idea runs in a day, at least two hours apart |
| `runs_per_day` | 12 | model runs, not notes |
| `settle_minutes` | 20 | how long a chat has to be quiet before it is read |
| `fact_check` | true | compare each note with its source before it is sent |
| `calendar` | true | calendar and reminders on the phone, if the app shares them |
| `gmail`, `google_calendar` | false | read them through `gwscli`, see above |
| `timezone` | Hermes' own | IANA name, for example `Europe/Berlin` |
| `skip_sources` | cron, subagent, oneshot, a2a, api_server, tool | kinds of sessions it never reads |
| `hindsight_url`, `hindsight_bank` | from the Hindsight plugin | see above |
| `gh_config_dir` | empty | only if `gh` is signed in with its own `GH_CONFIG_DIR` |
| `extra_tools` | empty | more tools a run may use |

Worth knowing before you change them:

- **Time zone.** Quiet hours, the daily limits and the idea hour all follow it. If your server runs on UTC and Hermes has no time zone set, set one here.
- **Idea hour.** It has to be outside quiet hours, or there will be no ideas.
- **Ideas per day.** Every idea is a run of its own, and those are the expensive ones. Three ideas cost about three times as much. The second and third do not use up `notes_per_day`, so there is still room for other notes. A run may also end without an idea.
- **Runs per day.** On a day with many chats, follow-ups can use up all runs before the idea gets its turn.
- **Extra tools.** This opens the read-only guard. Only add tools that cannot change anything.
- **Model.** Runs use the model your cron jobs use. To pin a cheaper one: `hermes cron edit <id> --model <model> --provider <provider>`. The source check follows the run's model. To give it another one, look for "Afterthought source check" under `hermes model` → *Configure auxiliary models*.

## What it can and cannot do

A run gets web search, page reading, a search over your earlier chats, read-only GitHub lookups through your `gh` CLI, Hindsight recall, and mail, calendar and reminders if you connected them. Every other tool is blocked by a hook, including the tools of your MCP servers. It cannot write files, run commands or send anything except its note. It offers to do things, and you say yes in the chat.

Your data: chat excerpts go to the model your cron jobs use, after Hermes' secret redaction. Questions go to your Hindsight server. Web searches and the pages it opens can hint at what you are working on. As with any agent that reads the web and private data, a malicious page could try to steer a run; read-only tools and the lookup limit keep the damage small, but do not make it impossible.

What it touches, in full:

- reads your chats from Hermes' `state.db`, never writes there
- reads `hindsight/config.json` for the server address, asks for `HINDSIGHT_API_KEY` through Hermes, and sends questions and searches to that server
- in embedded mode, starts the Hindsight daemon you already use, without passing on Hermes' keys
- runs `gh` with fixed, read-only commands, signed in as you
- runs `hermes cron run` for `hermes afterthought now` in a terminal
- with `gmail` or `google_calendar` on, runs `gwscli` with four fixed read commands, once an hour for the mail count, without Hermes' keys and with its telemetry off
- with a phone that shares them, asks the Hermes mobile app for three days of calendar and reminders
- creates two cron jobs and two small scripts in `~/.hermes/scripts/`, both removed by `afterthought remove`
- keeps everything it remembers in `~/.hermes/plugin-data/afterthought/data.db`. The texts a run has read are stored there until it ends, for the source check
- no telemetry

**Cost.** Checks without news are free. A run sends its whole context again with every lookup, so the totals are larger than you might expect. Measured on one installation with version 0.1, with most of the input served from the prompt cache:

| Run | Input tokens, cached ones included | Not cached | Output |
|---|---|---|---|
| Quiet follow-up | 30,000 to 100,000 | 7,000 to 24,000 | up to 3,000 |
| Follow-up with research | 350,000 to 750,000 | 46,000 to 103,000 | 7,000 to 12,000 |
| Idea | 240,000 to 2.3 million | 47,000 to 234,000 | 10,000 to 27,000 |

Version 0.2 reads far less per chat search. It has had one idea run so far: 455,000 input tokens, 86,000 of them not cached. The source check adds 2,000 to 5,000 input tokens per note, and mostly 400 to 3,000 output tokens (9,000 at worst).

The top idea figure is the run without Hindsight. With Hindsight, the look ahead and the idea run each ask your Hindsight server one long question, which runs on that server's own model. One look ahead used 167,000 input tokens there. On a model without prompt caching you pay for all of the input. The biggest saving is `idea_hour: -1`, after that a lower `runs_per_day`.

## Uninstall

```bash
hermes afterthought remove
hermes plugins remove afterthought
```

## Troubleshooting

**No notes for days.** That can be normal. `/afterthought why` shows whether it ran and what it dropped. Script errors are in `plugin-data/afterthought/errors.log`.

**Hindsight behind Cloudflare.** Cloudflare gives up after about two minutes, and the look ahead can take longer. `/afterthought` then shows `HTTP 524`. Use an address that does not pass through Cloudflare. If Hermes runs on the same machine or network, a line in the hosts file is enough: it points the same name straight at your server.

Afterthought sends its own user agent. The Hindsight plugin (as of 2.1.2) does not on its sessions calls, and Cloudflare may answer those with `403`, error 1010. Thoughts then stay silent with only a warning in the log. Use a URL that does not pass through Cloudflare, or allow the client there.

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
