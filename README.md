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

**Keeps an eye on what you ask for.** Say "tell me when that pull request is merged" or "let me know when it is back in stock". It looks regularly, writes when it has happened, and says so when it gives up. What is on GitHub is checked every half hour without a model.

**Looks into failures.** When one of your cron jobs or the checks of your pull request fail and stay broken for an hour, it looks for the cause and suggests a way out. If no model can run, because the account is empty for example, plain code tells you what broke.

**Watches your mail and calendar, if you let it.** It sees who wrote and the subject of new mail in Gmail, opens the few that matter, and connects them with your calendar and your chats. Off until you [set it up](docs/mail-and-calendar.md).

**Has one idea a day.** It takes something you own, build or once wished for, researches it, and suggests one concrete step. Every idea starts from another angle.

**Does the work ahead.** Where a note would end with "I could write that for you", it is already written: the config, the reply, the comparison, the list of steps. The draft comes attached, with one line that says what happens if you agree. Nothing is carried out before you do.

**Lets nothing drop.** With [Hindsight](https://hindsight.ai) connected, it asks once a day what is coming up and what is still open. Every point gets an answer: it is followed, or looked up and found done, or dropped with a reason you can read. Something that has been waiting for you alone for days gets one reminder, and another only if you answer "later".

**Checks itself.** Code makes sure that weekdays fit their dates. Then a second model call compares the note with the source it names. If the source says something else, or if something old is presented as new, the note is held back.

**Remembers your rules.** Tell your assistant once "concerts only within 100 km" or "nothing about work on weekends". It holds for every later note, and a second model call checks each note against it. Rules can only hold notes back, never allow more.

**Stays quiet otherwise.** Most runs end without a note, and it never writes about its own health.

Hindsight is optional, here is [what changes without it](docs/hindsight.md).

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

Answer a note as you would answer a person. The assistant has the note in its context, helps you with it, and records your reaction. If you do not answer but act on it in another chat, it notices that too. Topics you turn down stay away. Say "later" or "in three days" and the note comes back then, unless it has settled itself.

| Command | |
|---|---|
| `/afterthought` | what it is doing, and whether Hindsight answers |
| `/afterthought why` | the last runs: what it considered, what became of open points, what it held back and why |
| `/afterthought threads` | what it keeps an eye on |
| `/afterthought now`, `now idea` | run right away |
| `/afterthought google` | how to connect Gmail and Google Calendar, and whether they answer |
| `/afterthought settings` | what you changed, and what does not fit |
| `/afterthought off`, `on` | pause, resume. `off 2h`, `off 3d`, `off today` and `off 2026-12-28` end by themselves |
| `/afterthought mute <topic>` | no notes about this |
| `/afterthought rules`, `rule <text>`, `unrule 2` | what holds for every note |
| `/afterthought drafts`, `draft 3` | the work it has prepared, and one of them in full |
| `/afterthought 12 stop` | react to note 12: `used`, `known`, `outdated`, `no`, `stop`, or `later`, `later 3d` |
| `/afterthought drop 5` | stop keeping an eye on thread 5 |

![The answer to /afterthought why lists the last runs, the ideas they dropped, and a note that was held back because its source was too old.](docs/why.png)

*Made-up data again, printed by the real command.*

## Documentation

| | |
|---|---|
| [How it works](docs/how-it-works.md) | what starts a run, what it reads, how a note is checked and sent |
| [Settings](docs/settings.md) | every setting, with a short list of the ones most people need |
| [Mail and calendar](docs/mail-and-calendar.md) | connect Gmail, Google Calendar or the phone, and what happens with your mail |
| [Hindsight](docs/hindsight.md) | with it, without it, and how Thoughts fit in |
| [Several profiles](docs/profiles.md) | follow up on the chats of your other Hermes profiles too |
| [Privacy and cost](docs/privacy-and-cost.md) | who gets to see what, what is stored, tokens per run |
| [Troubleshooting](docs/troubleshooting.md) | no notes, wrong times, Hindsight behind Cloudflare |
| [Development](docs/development.md) | code map, tests, adding a setting |

## In short

- **Two cron jobs.** One checks every 30 minutes whether there is anything to do, without a model and at no cost. If there is, a model run reads, looks things up and may offer a note. The other job sends it at a fitting time.
- **Limits.** Three notes a day, 90 minutes apart, nothing from 22:00 to 08:00, twelve runs a day. Set `level` to `quiet` or `active` for less or more, or [change each one](docs/settings.md).
- **Hands off.** A run can search, read and look things up, and write drafts into its own folder. Every other tool is blocked, including those of your MCP servers. Your yes in the chat hands the draft to your normal assistant, with the approvals you have set there.
- **Your data.** Parts of your chats go to the model your cron jobs use, after Hermes' secret redaction. The same goes for mail and calendar, if you connect them. It runs `gh` and `gwscli` with fixed read commands, asks your Hindsight server, and keeps its notes in one local file. No telemetry. [Details](docs/privacy-and-cost.md).
- **Cost.** A quiet run reads 30,000 to 100,000 tokens, an idea several hundred thousand, most of them cached. `idea_hour: -1` saves the most. [Figures](docs/privacy-and-cost.md#cost).

## Uninstall

```bash
hermes afterthought remove
hermes plugins remove afterthought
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
