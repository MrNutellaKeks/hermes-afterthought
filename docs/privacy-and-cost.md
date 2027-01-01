# Privacy and cost

## Who gets to see what

| What | Goes to |
|---|---|
| Parts of your finished chats, after Hermes' secret redaction | the model your cron jobs use |
| Senders and subjects of new mail, mails it opens, calendar entries, reminders, if connected | the same model |
| Questions and searches | your Hindsight server, if you use one |
| Web searches | your search provider in Hermes. They can hint at what you are working on |
| Repository names | GitHub, signed in as you |
| Errors of your failed cron jobs, the end of the log of failed checks | the model your cron jobs use |

Nothing goes to the author of this plugin. There is no telemetry.

If you do not want your mail to reach that model, leave `gmail` off, or choose a model you trust with it for this job.

## What a run can do

A run gets web search, page reading, a search over your earlier chats, read-only GitHub lookups, Hindsight recall, and mail, calendar and reminders if you connected them. Every other tool is blocked by a hook, including the tools of your MCP servers. It cannot run commands, change anything of yours or send anything except its note. The only files it writes are [drafts](how-it-works.md#drafts) in its own folder, as plain text. When you say yes in the chat, your normal assistant takes over, with its own tools and the approvals you have set.

As with any agent that reads the web and private data, a malicious page could try to steer a run. Read-only tools and the limit on lookups keep the damage small, but do not make it impossible. A draft is the one thing from a run that your assistant may act on, so read the line after 👍 before you agree. After reading mail or a calendar, a run is [limited further](mail-and-calendar.md#mail-from-strangers).

## Everything it touches

- reads your chats from Hermes' `state.db`, never writes there
- with `extra_profiles`, does the same in those profiles, reads their `hindsight/config.json` and asks for their `HINDSIGHT_API_KEY` through Hermes
- reads `hindsight/config.json` for the server address, asks for `HINDSIGHT_API_KEY` through Hermes, and sends questions and searches to that server
- in embedded mode, starts the Hindsight daemon you already use, without passing on Hermes' keys
- runs `gh` with fixed, read-only commands, signed in as you
- asks GitHub through `gh` every half hour for the checks of your open pull requests, and for the state of what you asked it to watch. `failed_pulls: false` turns the first off
- reads the state and the last error of your cron jobs from `cron/jobs.json`
- runs `hermes cron run` for `hermes afterthought now` in a terminal
- with `gmail` or `google_calendar` on, runs `gwscli` with four fixed read commands, once an hour for the mail count, without Hermes' keys and with its telemetry off
- with a phone that shares them, asks the Hermes mobile app for the next days of calendar and reminders
- writes drafts to `~/.hermes/plugin-data/afterthought/drafts/`, and sends them to the chat that gets the notes. `draft_attach: false` keeps them at home
- creates two cron jobs and two small scripts in `~/.hermes/scripts/`, both removed by `afterthought remove`

## What it keeps

Drafts are deleted after 30 days. Everything else it remembers is in one file, `~/.hermes/plugin-data/afterthought/data.db`: threads, open points, your rules, notes with your reactions, how many mails of a sender went unopened, and a short summary of each run. A reaction found in a chat includes up to 200 characters of what you wrote there. The texts a run has read are stored there until it ends, for the source check. A run that dies leaves them there until a later run finishes, a day or more afterwards.

A note about a mail stays in that file, and when you talk about it, in that chat. If a memory plugin stores your chats, it is there too. Google's [terms for AI tools](https://workspace.google.com/terms/ai-tools), in force from February 2027, limit how long such data may be kept, and want it deleted once you disconnect.

## Cost

Checks without news are free. A run sends its whole context again with every lookup, so the totals are larger than you might expect. Measured on one installation, with most of the input served from the prompt cache:

| Run | Version | Input tokens, cached ones included | Not cached | Output |
|---|---|---|---|---|
| Quiet follow-up | 0.1 | 30,000 to 100,000 | 7,000 to 24,000 | up to 3,000 |
| Follow-up with research | 0.1 | 350,000 to 750,000 | 46,000 to 103,000 | 7,000 to 12,000 |
| Idea | 0.1 | 240,000 to 2.3 million | 47,000 to 234,000 | 10,000 to 27,000 |
| Idea, one run | 0.2 | 455,000 | 86,000 | |
| Five open points, first day | 0.6 | 449,000 | 53,000 | 17,000 |
| Five open points, some seen before | 0.6 | 161,000 | 31,000 | 9,000 |

Version 0.2 reads far less per chat search. The top figure for ideas is a run without Hindsight.

The runs with open points happen once a day at most, and only with Hindsight. `look_ahead: false` turns them off.

On top of that:

- The source check takes 2,000 to 5,000 input tokens per note, and mostly 400 to 3,000 output tokens (9,000 at worst).
- A draft adds what the run writes, up to 12,000 characters, and makes the check of its note longer.
- With Hindsight, the look ahead and the idea run each ask your server one long question, which runs on that server's own model. One look ahead used 167,000 input tokens there.
- Mail adds runs. In one inbox with about seven mails a day, half of them newsletters, it came to four or five extra runs on a normal day. Since 0.7 a sender whose last three mails no run opened starts none.
- Something you asked it to watch outside GitHub adds a run a day until it has happened.

On a model without prompt caching you pay for all of the input.

**To spend less**, in this order: `idea_hour: -1`, a lower `runs_per_day`, a higher `mail_gap_minutes`, a cheaper [model for the job](settings.md#which-model).
