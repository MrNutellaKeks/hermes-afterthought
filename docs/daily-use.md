# Daily use

Afterthought writes to you in the chat you chose at setup. This example shows all the parts a note can have:

```
💭 You enter every new service in your Cloudflare tunnel by hand. One wildcard rule in
front of the catch-all rule makes that unnecessary. The rule is ready, with the steps
to test it.

👍 I add the rule to your tunnel, leave the others as they are, and test it with a new
subdomain.
📎 Wildcard rule for the tunnel

#7 · https://developers.cloudflare.com/cloudflare-one/
```

| | |
|---|---|
| 💭 | what it found |
| 👍 | what will be done if you say yes, and nothing beyond that. Only with a [draft](#drafts) |
| 📎 | the draft, attached as a file |
| `#7 · …` | the number of the note, and the source it is based on |

## Answering a note

Answer as you would answer a person. Your assistant has the note in its context, helps you with it, and records your reaction:

| You say something like | It counts as | And then |
|---|---|---|
| "yes please", "good catch" | `used` | your assistant gets to work |
| "I knew that" | `known` | |
| "that is long done" | `outdated` | |
| "no, not that one" | `no` | this one is turned down |
| "stop telling me about this" | `stop` | no more notes on the whole topic |
| "not now", "on Saturday" | `later` | it comes back then, or after three days. If the matter has settled itself by then, it stays quiet |

You do not have to answer. If you do what a note says and mention it in another chat, a later run notices. After five notes in a row without any reaction it slows down to one a day.

Without the assistant: `/afterthought 7 known`, or `/afterthought 7 later 3d`.

## Drafts

If what a note offers comes down to a text, that text is already written when the note arrives. It can be a letter, a config, a list of commands, a comparison or a plan.

- **Say yes**, and your assistant takes the draft over. It looks at the real state first, settles what the draft left open, and tells you what it changed. It asks again before anything that deletes, costs money or reaches other people, unless the line after 👍 names it.
- **Say "show me"**, and it shows the draft and does nothing.
- **Edit the file** if you like. Your assistant reads it at the moment you agree.

Lines marked with ❓ are what the run could not see or what you have to decide. Everything else was compared with what the run had read, but [that check is not perfect](how-it-works.md#how-well-the-checks-work), so read a draft before you agree.

`/afterthought drafts` lists them, `/afterthought draft 3` shows one in full. They are deleted after 30 days. If you only want notes, set `drafts: false`.

## Rules

Say in any chat what should hold for every note:

- "Concerts only within 100 km."
- "No ideas that cost money."
- "Nothing about work on weekends."

Each note is checked against your rules before it goes out. One that breaks a rule is held back. If the rule is only about some days of the week, the note waits until they are over.

Assistants sometimes put such a sentence into their general memory, where Afterthought does not see it. The next run then finds it in the chat and makes it a rule. To be sure at once, use `/afterthought rule <text>`.

`/afterthought rules` shows all of them, `/afterthought unrule 2` takes one back. Rules can only hold notes back. For more notes or other hours there are [settings](settings.md).

## Things to watch

Ask in any chat:

- "Tell me when that pull request is merged."
- "Let me know when it is back in stock."
- "Keep an eye on that ticket, and if they answer, summarize it."

It writes when it has happened. Your daily limit does not count for such a note, because you asked for it. After 30 days it tells you that nothing has happened and stops, unless you named another day.

Issues, pull requests and releases on GitHub are checked every half hour without a model. Everything else is looked at once a day, or as often as you say. For a time you know in advance, a plain reminder from Hermes is the better tool.

`/afterthought threads` shows what it has an eye on, and `/afterthought drop 5` ends one.

## Peace and quiet

| | |
|---|---|
| `/afterthought off` | until you turn it on again |
| `/afterthought off 2h`, `3d`, `today`, `2027-01-28` | until then |
| `/afterthought mute <topic>` | nothing about this topic. `unmute` takes it back |

It sends nothing at night and waits while you are in the middle of a chat. [Settings](settings.md#notes) has the hours.

## All commands

They work in a chat with `/afterthought …` and in a terminal with `hermes afterthought …`, unless your Hermes runs plugins in a [host of their own](troubleshooting.md#hermes-afterthought-does-not-exist).

| Command | |
|---|---|
| `/afterthought` | is it on, when did it last run, does everything it needs answer |
| `/afterthought setup` | start, or send the notes to this chat from now on |
| `/afterthought why` | the last runs: what they considered, what became of open points, what was held back and why |
| `/afterthought now`, `now idea` | run right away |
| `/afterthought threads`, `drop 5` | what it keeps an eye on, and how to end that |
| `/afterthought drafts`, `draft 3` | the work it has prepared, and one of them in full |
| `/afterthought rules`, `rule <text>`, `unrule 2` | what holds for every note |
| `/afterthought mute <topic>`, `unmute <topic>` | no notes about this |
| `/afterthought 7 <reaction>` | react to note 7: `used`, `known`, `outdated`, `no`, `stop`, `later`, `later 3d` |
| `/afterthought off`, `on` | pause and resume |
| `/afterthought settings` | what you changed, and which values do not fit |
| `/afterthought google` | how to connect Gmail and Google Calendar, and whether they answer |
| `/afterthought remove` | delete its cron jobs and scripts |
