![Afterthought: your assistant keeps thinking after the chat has ended.](docs/banner.png)

# Afterthought

A plugin for [Hermes Agent](https://hermes-agent.nousresearch.com) that writes to you first. It reads your chats once they have gone quiet, follows up on what is still open, and sends you a note when it has found something worth your time.

![In July a chat about a Discord bot with voice messages ends. In December the assistant finds a voice model that fits, writes about it, and builds the bot after the answer.](docs/demo.gif)

*A real note and what came of it, translated and shortened. The chat window is drawn.*

Ten of the 18 notes it sent me in its first eleven days were ideas like this one. Some of the others, also real and shortened:

| The note | How it got there |
|---|---|
| 💭 The old worker is running again, although we stopped it at 16:20. Two of them are posting at once now. Stop it before you switch the DNS. | It had read the chat about the migration and opened the health page to see whether the plan held. |
| 💭 The checks on your main branch have been failing since this evening. Tell me, and I will look into it. | It looked at the repository again after three merges. I said yes. |
| 💭 The 22 mockups for your display have been waiting for your choice since 21 December. | Nothing but my answer was missing, for four days. |
| 💭 On 18 February Roblox moves all R15 games to new avatar joints. If yours still opts out, animations can break. | An idea too. It was looking for risks in my projects that nobody had checked. |

## What you get

| | |
|---|---|
| **Follow-ups** | It keeps a list of what stays open after a chat: a promise, a postponed decision, a pull request in review, a date. When one is due it looks at the current state first, and then decides whether you need to hear about it. |
| **Work done ahead** | Where a note would end with "I could write that for you", it is already written and attached: the config, the reply, the comparison. Nothing is carried out before your yes. |
| **An eye on things** | "Tell me when that pull request is merged." It looks regularly and writes when it has happened. |
| **A look at failures** | When a cron job or the checks of your pull request stay broken for an hour, it looks for the cause and a way out. |
| **One idea a day** | It takes something you own, build or once wished for, researches it, and suggests one concrete step. |
| **Your rules** | Say "concerts only within 100 km" once, and it holds for every later note. |
| **Mail and calendar** | Gmail, Google Calendar or the calendar on your phone, read-only. Off until you [connect them](docs/mail-and-calendar.md). |

It uses the model of your cron jobs; mine is DeepSeek V4.1 Flash. With [Hindsight](docs/hindsight.md) as long-term memory it knows more about you and asks once a day what is coming up, but it does not need it.

Most runs end without a note. You get three a day at most, plus what you asked it to watch, and none at night. Before a note goes out, a second model call compares it with its source and holds it back if the source says something else. That catches [most mistakes, not all](docs/how-it-works.md#how-well-the-checks-work).

## Install

You need Hermes 1.0 or newer with a messaging platform connected.

```bash
hermes plugins install MrNutellaKeks/hermes-afterthought --enable
```

Then write this in the chat where you want to get the notes:

```
/afterthought setup
```

That is all. Nothing runs before setup, and the first note can take a day or two. [Getting started](docs/getting-started.md) says what to expect, and how to update.

## Use

Answer a note as you would answer a person. "Yes, do it", "not now" and "I already knew that" all work: your assistant knows the note, helps you with it, and remembers how you reacted.

| | |
|---|---|
| `/afterthought` | is it on, and does everything it needs answer |
| `/afterthought why` | what the last runs considered, and what was held back |
| `/afterthought off 3d` | a break that ends by itself |
| `/afterthought rules` | what holds for every note |

There are [more commands](docs/daily-use.md#all-commands), but you can go a long way without them.

![The answer to /afterthought why lists the last runs, what they dropped, and a note that was held back because it named the wrong version.](docs/why.png)

*Two real runs, translated and shortened, printed by the real command. The first try of #26 named a version its source did not have, so it was held back and corrected.*

## Before you install

- **Your chats go to a model.** Parts of finished chats are sent to the model your cron jobs use, after Hermes' secret redaction. So are mail and calendar, if you connect them. There is no telemetry, and nothing goes to me.
- **A run cannot act.** It can search, read and write drafts into its own folder. A hook blocks every other tool, including those of your MCP servers. Your yes hands a draft to your normal assistant, which works with the approvals you have set.
- **What it touches.** It reads Hermes' chat database and cron job list, asks your Hindsight server if you have one, and runs `gh` and `gwscli` with fixed read commands. Setup creates two cron jobs and two small scripts. [The full list](docs/privacy-and-cost.md#everything-it-touches).
- **What it costs.** A script checks for work every 30 minutes without a model. On my installation that led to about seven model runs a day with 1.5 million input tokens, nine tenths of them cached. [Figures, and how to spend less](docs/privacy-and-cost.md#cost).

## Documentation

| Start here | |
|---|---|
| [Getting started](docs/getting-started.md) | install, the first days, updates, uninstall |
| [Daily use](docs/daily-use.md) | answering notes, drafts, rules, things to watch, all commands |
| [Settings](docs/settings.md) | more notes, fewer, other hours, less cost |
| [Troubleshooting](docs/troubleshooting.md) | no notes, wrong times, trouble with a service |

| Connect more | |
|---|---|
| [Mail and calendar](docs/mail-and-calendar.md) | Gmail, Google Calendar, the phone |
| [Hindsight](docs/hindsight.md) | what it adds, and what changes without it |
| [Several profiles](docs/profiles.md) | follow up on your other Hermes profiles too |

| Look inside | |
|---|---|
| [How it works](docs/how-it-works.md) | what starts a run, how a note is checked and sent |
| [Privacy and cost](docs/privacy-and-cost.md) | who sees what, what is stored, tokens per run |
| [Development](docs/development.md) | code map, tests, adding a setting |
| [Changelog](CHANGELOG.md) | what is new |

Questions, bugs and ideas are welcome in the [issues](https://github.com/MrNutellaKeks/hermes-afterthought/issues).

## Star history

<a href="https://www.star-history.com/?repos=mrnutellakeks%2Fhermes-afterthought&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=mrnutellakeks/hermes-afterthought&type=date&legend=top-left" />
 </picture>
</a>

MIT license. No dependencies beyond Hermes and the Python standard library. Not affiliated with Nous Research or Hindsight.
