# Getting started

## What you need

- Hermes 1.0 or newer
- a messaging platform connected to it, Telegram for example, so that a note can reach you
- a model for your cron jobs that can use tools

Useful, but not needed: [Hindsight](hindsight.md) as long-term memory, the `gh` command signed in to GitHub, and [Gmail or a calendar](mail-and-calendar.md).

## Install

```bash
hermes plugins install MrNutellaKeks/hermes-afterthought --enable
```

Then, in the chat where you want to get the notes:

```
/afterthought setup
```

From a terminal you have to name the chat: `hermes afterthought setup telegram:12345`.

Nothing runs before setup. Setup creates two cron jobs, `afterthought-think` and `afterthought-speak`, and tells you whether it found Hindsight.

## The first days

The first run reads what you talked about in the last seven days. It starts once a chat has been quiet for 20 minutes, so do not wait for it in the middle of one.

Do not expect a note right away. Most runs end without one, because nothing they found would have changed what you do. To see that it works, ask for `/afterthought why` after an hour or two: it lists what each run looked at and why it kept quiet. `/afterthought now` starts a run at once.

Two things make it better quickly:

- **React to notes**, also to the bad ones. "I knew that", "not interested" and "later" all count, and later runs see them.
- **Say what you never want to hear.** "No ideas that cost money" is a [rule](daily-use.md#rules), and it holds from then on.

If it is too much or too little, change one setting, [`level`](settings.md#start-here): `quiet`, `normal` or `active`.

## Update

```bash
hermes plugins update afterthought
```

Then run setup once more, with the same chat as before. It writes the two scripts and the cron jobs anew and keeps everything else. What changed is in the [changelog](../CHANGELOG.md).

## Uninstall

```bash
hermes afterthought remove
hermes plugins remove afterthought
```

The first command deletes the cron jobs and scripts, the second the plugin. What it had remembered stays in `~/.hermes/plugin-data/afterthought/` until you delete that folder.
