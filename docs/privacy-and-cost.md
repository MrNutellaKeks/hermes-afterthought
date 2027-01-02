# Privacy and cost

## Who gets to see what

| What | Goes to |
|---|---|
| Parts of your finished chats, after Hermes' secret redaction | the model your cron jobs use |
| Senders and subjects of new mail, mails it opens, calendar entries, reminders, if connected | the same model |
| Errors of your failed cron jobs, the end of the log of failed checks | the same model |
| Questions and searches | your Hindsight server, if you use one |
| Web searches | your search provider in Hermes. They can hint at what you are working on |
| Repository names | GitHub, signed in as you |

Nothing goes to the author of this plugin. There is no telemetry.

If you do not want your mail to reach that model, leave `gmail` off, or choose a model you trust with it [for this job](settings.md#which-model).

## What a run can do

A run gets web search, page reading, a search over your earlier chats, read-only GitHub lookups, Hindsight recall, and mail, calendar and reminders if you connected them. Every other tool is blocked by a hook, including the tools of your MCP servers. It cannot run commands, change anything of yours or send anything except its note. The only files it writes are [drafts](daily-use.md#drafts) in its own folder, as plain text. When you say yes in the chat, your normal assistant takes over, with its own tools and the approvals you have set.

As with any agent that reads the web and private data, a malicious page could try to steer a run. Read-only tools and the limit on lookups keep the damage small, but do not make it impossible. A draft is the one thing from a run that your assistant may act on, so read the line after 👍 before you agree. After reading mail or a calendar, a run is [limited further](mail-and-calendar.md#mail-from-strangers).

## Everything it touches

**In Hermes**

- reads your chats from `state.db`, never writes there
- reads the state and the last error of your cron jobs from `cron/jobs.json`
- creates two cron jobs and two small scripts in `~/.hermes/scripts/`, all removed by `/afterthought remove`
- runs `hermes cron run` for `hermes afterthought now` in a terminal
- writes its data and its drafts to `~/.hermes/plugin-data/afterthought/`, and sends drafts to the chat that gets the notes. `draft_attach: false` keeps them at home

**Hindsight**, if you use it

- reads `hindsight/config.json` for the server address and the bank, and asks for `HINDSIGHT_API_KEY` through Hermes. A key in that file is not used
- sends questions and searches to that server
- in embedded mode, starts the Hindsight daemon you already use, without passing on Hermes' keys

**Programs**, each with fixed read-only commands, signed in as you and without Hermes' keys

- `gh`, every half hour for the checks of your open pull requests and for what you asked it to watch. `failed_pulls: false` turns the first off
- `gwscli`, only with `gmail` or `google_calendar` on, once an hour for the mail count, with its telemetry off

**Only if you set it up**

- the Hermes mobile app is asked for the next days of calendar and reminders, if the phone shares them
- with `extra_profiles`, it reads the chats and the `hindsight/config.json` of those profiles too, and asks for their `HINDSIGHT_API_KEY` through Hermes

## What it keeps

Drafts are deleted after 30 days. Everything else it remembers is in one file, `~/.hermes/plugin-data/afterthought/data.db`: threads, open points, your rules, notes with your reactions, how many mails of a sender went unopened, and a short summary of each run. A reaction or a rule found in a chat includes up to 200 characters of what you wrote there. The texts a run has read are stored there until it ends, for the source check. A run that dies leaves them there until a later run finishes, a day or more afterwards.

A note about a mail stays in that file, and when you talk about it, in that chat. If a memory plugin stores your chats, it is there too. Google's [terms for AI tools](https://workspace.google.com/terms/ai-tools), in force from February 2027, limit how long such data may be kept, and want it deleted once you disconnect.

## Cost

Checks without news are free. A run sends its whole context again with every lookup, so the totals are larger than you might expect, but most of it comes from the prompt cache.

These are 63 runs on my installation with versions 0.6 and 0.7, from 25 December 2026 to 1 January 2027, on DeepSeek V4.1 Flash, with Hindsight, Gmail and Google Calendar connected:

| | Input tokens, cached ones included | Not cached | Output |
|---|---|---|---|
| **Follow-up run**, in the middle | 67,000 | 12,000 | 1,700 |
| most of them | 34,000 to 235,000 | 9,500 to 23,000 | 600 to 5,500 |
| **Idea run**, in the middle | 550,000 | 44,000 | 10,000 |
| all eight of them | 240,000 to 1.5 million | 25,000 to 190,000 | 6,500 to 44,000 |
| **A day**, in the middle | 1.5 million | 160,000 | 29,000 |
| the most on one day | 2.5 million | 330,000 | 61,000 |

There were 5 to 12 runs a day, mostly seven. To get a price, multiply with what your provider charges for cached input, other input and output. On a model without prompt caching you pay for all of the input.

Not in this table:

- The source check takes 2,000 to 5,000 input tokens per note, and mostly 400 to 3,000 output tokens. With a long draft it can be 10,000 of each, and more on a bad day. Setup makes one more small one to see whether it works.
- Drafts came with 0.8. A run writes up to 12,000 characters for one.
- With Hindsight, the look ahead and the idea run each ask your server one long question, which runs on that server's own model. One look ahead used 167,000 input tokens there.
- Something you asked it to watch outside GitHub adds a run a day until it has happened.

**To spend less**, in this order: `idea_hour: -1`, a lower `runs_per_day`, a higher `mail_gap_minutes`, a cheaper [model for the job](settings.md#which-model).
