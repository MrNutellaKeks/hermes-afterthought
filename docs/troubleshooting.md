# Troubleshooting

Three commands answer most questions:

| | |
|---|---|
| `/afterthought` | is it on, does everything it needs answer |
| `/afterthought why` | what the last runs considered, and why notes were held back |
| `/afterthought settings` | what you changed, and which values do not fit |

## No notes for days

That can be normal, most runs end without one. Look at `/afterthought why`.

- **It shows recent runs.** Then it works and found nothing worth an interruption.
- **It shows no runs.** Check that `/afterthought` says *On*, that quiet hours do not cover the whole day, and that `runs_per_day` is not 0. Script errors are in `~/.hermes/plugin-data/afterthought/errors.log`.
- **It shows notes that were held back.** The reason stands next to each.
- **Only one a day arrives.** After five notes without a reaction it slows down. Doing what a note says counts as one, if you mention it in a chat. React to one, or change `ignored_notes`.

## No ideas

`idea_hour` has to be outside quiet hours. On a day with many chats, follow-ups can use up `runs_per_day` before the idea gets its turn. A run may also end without an idea, `/afterthought why` lists what it dropped.

## Notes at the wrong time of day

Quiet hours, daily limits and the idea hour follow the time zone. If your server runs on UTC and Hermes has no time zone set, set `timezone`.

## A changed schedule has no effect

`think_schedule` and `speak_schedule` are written into the cron jobs by setup. Run `/afterthought setup` once more.

## Hindsight

**`HTTP 524`.** Cloudflare gives up after about two minutes, and the look ahead can take longer. Use an address that does not pass through Cloudflare. If Hermes runs on the same machine or network, a line in the hosts file is enough: it points the same name straight at your server.

**Thoughts stay silent.** Afterthought sends its own user agent. The Hindsight plugin (as of 2.1.3) does not on its sessions calls, and Cloudflare may answer those with `403`, error 1010, with only a warning in the log. Use a URL that does not pass through Cloudflare, or allow the client there.

**0 memories.** The bank is probably not yours, set `hindsight_bank`.

## Google

`/afterthought google` tests both and repeats the setup steps when something is missing. *Not signed in* also appears when the sign-in was made as another user than the one Hermes runs as.

## `hermes afterthought` does not exist

With `plugins.isolation: host` there is no `hermes afterthought` in the terminal. The chat command works.
