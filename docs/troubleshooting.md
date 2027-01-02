# Troubleshooting

Three commands answer most questions:

| | |
|---|---|
| `/afterthought` | is it on, does everything it needs answer |
| `/afterthought why` | what the last runs considered, and why notes were held back |
| `/afterthought settings` | what you changed, and which values do not fit |

Nothing here helps? Open an [issue](https://github.com/MrNutellaKeks/hermes-afterthought/issues) with the answer of `/afterthought`, and take out addresses you do not want to show.

## No notes for days

That can be normal, most runs end without one. Look at `/afterthought why`.

- **It shows recent runs.** Then it works and found nothing worth an interruption.
- **It shows no runs.** Check that `/afterthought` says *On*, that quiet hours do not cover the whole day, and that `runs_per_day` is not 0. Then run `hermes afterthought now` in a terminal: it says when no run began. Script errors are in `~/.hermes/plugin-data/afterthought/errors.log`.
- **It shows notes that were held back.** The reason stands next to each.
- **They were held back because *the check could not run*.** `/afterthought` shows the error. Often the account is empty or the model cannot give structured answers. Choose another one for the [source check](settings.md#which-model), then run setup once more, which tries it. `fact_check: false` sends notes unchecked, unless you have rules.
- **It ends with *failed*, or `/afterthought` says the last run failed.** `hermes cron runs` has the reason. An empty model account is a common one.
- **Only one a day arrives.** After five notes without a reaction it slows down. Doing what a note says counts as one, if you mention it in a chat. React to one, or change `ignored_notes`.
- **You updated from 0.6.0 or older, and `~/.hermes/scripts` is a link to another folder.** The old scripts never found your chats ([#2](https://github.com/MrNutellaKeks/hermes-afterthought/issues/2)). Run setup once more, that writes them anew. The `plugin-data/afterthought` folder they left next to the linked one can go.

## No ideas

`idea_hour` has to be outside quiet hours. On a day with many chats, follow-ups can use up `runs_per_day` before the idea gets its turn. A run may also end without an idea, `/afterthought why` lists what it dropped.

## A note without its draft

The note has a line with 📎 but no file came with it. `/afterthought drafts` has the numbers, and `/afterthought draft <number>` shows the text. Your assistant can show it too.

Drafts are deleted after 30 days. If you say yes later than that, your assistant does the work anew.

## A rule is ignored

Look at `/afterthought rules`.

- **The rule is missing.** Your assistant has probably put it into its general memory. Tell Afterthought directly: `/afterthought rule <text>`.
- **It is there.** Word it so that a stranger could apply it: "concerts only within 100 km of Bern" instead of "not too far away".

What you asked it to watch, or put off with "later", comes in spite of a rule.

## Notes at the wrong time of day

Quiet hours, daily limits and the idea hour follow the time zone. If your server runs on UTC and Hermes has no time zone set, set `timezone`.

## A changed schedule has no effect

`think_schedule` and `speak_schedule` are written into the cron jobs by setup. Run `/afterthought setup` once more.

## Hindsight

**`HTTP 401` or `403`, although the memory plugin works.** Its key is probably in `hindsight/config.json`. Since 0.8.1 Afterthought only takes it from `HINDSIGHT_API_KEY`, so set that as well: `hermes config set HINDSIGHT_API_KEY <key>`.

**`HTTP 524`.** Cloudflare gives up after about two minutes, and the look ahead can take longer. Use an address that does not pass through Cloudflare. If Hermes runs on the same machine or network, a line in the hosts file is enough: it points the same name straight at your server.

**The last long question got no answer.** Your server was slower than four minutes, or busy. The run went on without it and asks again the next day. If it happens every day, `look_ahead: false` saves the wait.

**Thoughts stay silent.** Afterthought sends its own user agent. The Hindsight plugin (as of 2.1.3) does not on its sessions calls, and Cloudflare may answer those with `403`, error 1010, with only a warning in the log. Use a URL that does not pass through Cloudflare, or allow the client there.

**0 memories.** The bank is probably not yours, set `hindsight_bank`.

## Google

`/afterthought google` tests both and repeats the setup steps when something is missing. *Not signed in* also appears when the sign-in was made as another user than the one Hermes runs as.

## `hermes afterthought` does not exist

With `plugins.isolation: host` there is no `hermes afterthought` in the terminal. The chat command works.
