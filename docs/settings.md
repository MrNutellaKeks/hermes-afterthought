# Settings

Everything here can be changed in three places:

- in the desktop app under **Settings → Plugins → Afterthought**
- in a terminal with `hermes plugins config afterthought`
- one at a time: `hermes config set plugins.entries.afterthought.settings.quiet_start "22:30"`

`/afterthought settings` lists what you changed. A value that does not fit is corrected to the nearest one that does, and `/afterthought` says so.

Changes count from the next check on. Only the two schedules need `/afterthought setup` once more.

## Start here

Pick a level first. It sets the limits that decide how much you hear, and for many people that is all.

| `level` | Notes a day | Time between them | Runs a day | Ideas a day | Looks for mail | Runs because of mail |
|---|---|---|---|---|---|---|
| quiet | 1 | 4 hours | 6 | none | every 2 hours | 6 hours apart |
| normal | 3 | 90 minutes | 12 | 1 | every hour | 3 hours apart |
| active | 6 | 45 minutes | 24 | 2 | every 30 minutes | 1 hour apart |

The level also tells the model how high the bar for a note is. `active` allows twice as many runs and ideas as `normal`, so expect up to twice the cost.

**What you set yourself wins over the level.** With `level: quiet` and `notes_per_day: 3` you get up to three notes a day and the rest of `quiet`. The form in the app always shows the values of `normal` for what you have not changed, `/afterthought settings` shows what the level sets. To give a setting back to the level, run `hermes config unset plugins.entries.afterthought.settings.notes_per_day`.

For everything else, a few settings go a long way:

| I want | Change |
|---|---|
| fewer notes | `level: quiet`, or take kinds out of `note_kinds` |
| no notes at night or in the morning | `quiet_start`, `quiet_end` |
| no concerts far away, nothing about work on weekends | tell your assistant, or `/afterthought rule <text>`. [Rules](daily-use.md#rules) are not settings |
| notes without prepared work | `drafts: false` |
| no reminders about things I left lying | `reminders_per_day: 0` |
| nothing about failed jobs or checks | `failed_jobs: false`, `failed_pulls: false` |
| to sleep in on Saturday and Sunday | `weekend_quiet_end: "10:00"` |
| lower cost | `idea_hour: -1` first, then a lower `runs_per_day` |
| more ideas | `ideas_per_day: 2` or more |
| to hear about mail sooner | `mail_gap_minutes: 60` and `mail_check_minutes: 30`, which means more runs |
| fewer runs because of mail | `mail_ignore_after: 1`, `mail_gap_minutes: 360`, or `updates` added to `mail_newsletters` |
| some mail kept out entirely | `mail_skip_senders` |
| another tone, language or focus | `extra_instructions` |

## Notes

The defaults in these tables are the ones of `normal`.

| Setting | Default | Range | |
|---|---|---|---|
| `level` | normal | quiet, normal, active | how much it speaks up, [see above](#start-here) |
| `notes_per_day` | 3 | 0 to 50 | of several ideas on one day only the first counts |
| `gap_minutes` | 90 | 0 to 1440 | shortest time between two notes |
| `quiet_start` | 22:00 | | nothing is sent and no model runs from here |
| `quiet_end` | 08:00 | | until here. The same time twice turns quiet hours off |
| `weekend_quiet_start` | empty | | the same for the nights before Saturday and Sunday. Empty uses `quiet_start` |
| `weekend_quiet_end` | empty | | the same for Saturday and Sunday morning. Empty uses `quiet_end` |
| `note_kinds` | heads_up, answer, prepared, follow_up, reminder, idea | | the kinds you want, [explained here](how-it-works.md#kinds-of-notes) |
| `note_length` | 700 | 100 to 3000 | characters |
| `note_expires_hours` | 36 | 1 to 336 | a note that could not be sent by then is dropped. A run can set an earlier time |
| `waiting_notes` | 3 | 1 to 20 | while this many wait to be sent, new ones are refused |
| `repeat_days` | 45 | 1 to 365 | how far back a note is compared with earlier ones |
| `thread_gap_hours` | 48 | 0 to 720 | shortest time between two notes on the same thread |
| `reminders_per_day` | 1 | 0 to 10 | about something that waits for you and was forgotten, once each. 0 turns them off |
| `reminder_days` | 3 | 0 to 60 | how long it has to lie before it is worth a reminder |
| `later_days` | 3 | 1 to 60 | when a note comes back that you answered with `later`, if you named no time |
| `busy_minutes` | 10 | 0 to 240 | how long a note waits after your last message |
| `busy_hold_hours` | 3 | 0 to 48 | how long it waits at most while you keep chatting |
| `ignored_notes` | 5 | 0 to 50 | after this many in a row without a reaction, one note a day. 0 turns this off |
| `speak_schedule` | `*/10 * * * *` | | how often a note may go out. Cron expression, needs setup |

## Runs

| Setting | Default | Range | |
|---|---|---|---|
| `runs_per_day` | 12 | 0 to 96 | model runs of both kinds |
| `settle_minutes` | 20 | 1 to 1440 | how long a chat has to be quiet before it is read |
| `chats_per_run` | 6 | 1 to 20 | finished chats in one run. More wait for the next one |
| `chat_chars` | 6000 | 1000 to 30000 | how much of each chat, newest part first |
| `first_look_days` | 7 | 1 to 60 | how old a chat may be to be read by itself. Older ones are only found by searching |
| `lookups_per_run` | 25 | 0 to 200 | web searches and opened pages |
| `extra_instructions` | empty | | your own words for every run, [examples](#your-own-instructions) |
| `think_schedule` | `7,37 * * * *` | | how often it checks for work. Cron expression, needs setup. Nothing else can happen more often than this |

## Ideas

| Setting | Default | Range | |
|---|---|---|---|
| `idea_hour` | 15 | -1 to 23 | ideas start from this hour, outside quiet hours. -1 turns them off |
| `ideas_per_day` | 1 | 0 to 10 | each one is a run of its own, the most expensive kind |
| `idea_gap_minutes` | 120 | 0 to 1440 | shortest time between two |
| `idea_angles` | empty | | your own starting points, used in turn. Empty uses the [built-in seven](how-it-works.md#an-idea-run) |

## Look ahead

| Setting | Default | Range | |
|---|---|---|---|
| `look_ahead` | true | | ask Hindsight once a day what is coming up |
| `look_ahead_days` | 3 | 1 to 14 | for that question and for the calendars |

## Drafts

The [work it does ahead](daily-use.md#drafts).

| Setting | Default | Range | |
|---|---|---|---|
| `drafts` | true | | write what a note would otherwise only offer. Off: it offers |
| `drafts_per_run` | 2 | 0 to 10 | how many a run may write |
| `draft_chars` | 12000 | 1000 to 50000 | longest draft, in characters |
| `draft_attach` | true | | send the file along with the note. Off: the note names the draft, and you ask to see it |
| `draft_days` | 30 | 1 to 365 | after this many days the file is deleted, unless its note is still to come |

## Watching

[What you asked it to watch](daily-use.md#things-to-watch), and [what breaks on its own](how-it-works.md#failures).

| Setting | Default | Range | |
|---|---|---|---|
| `watch_hours` | 24 | 1 to 720 | how often a run looks at something you asked it to watch. You can name another rhythm when you ask. Issues, pull requests and releases on GitHub are checked with every check for work, for free |
| `watch_days` | 30 | 1 to 365 | when it gives up, and tells you so |
| `failed_jobs` | true | | look into cron jobs of yours that failed |
| `failed_pulls` | true | | look into failed checks on your own open pull requests, drafts aside |
| `failure_minutes` | 60 | 0 to 1440 | how long something has to stay broken before it counts |

## Source check

| Setting | Default | Range | |
|---|---|---|---|
| `fact_check` | true | | compare each note with its source, one small model call |
| `news_days` | 30 | 1 to 365 | how old something may be and still be called new |
| `failed_checks` | 3 | 1 to 20 | after this many failed notes a run sends no more. The same number counts for a check that does not answer |

## Mail

How to connect it: [Mail and calendar](mail-and-calendar.md).

| Setting | Default | Range | |
|---|---|---|---|
| `gmail` | false | | read Gmail |
| `mail_query` | in:inbox | | which mail counts as new, in Gmail's search language |
| `mail_check_minutes` | 60 | 10 to 1440 | how often new mail is counted. Free |
| `mail_gap_minutes` | 180 | 0 to 1440 | how often new mail may start a run |
| `mails_per_run` | 25 | 1 to 50 | how many subjects a run sees, the newest ones |
| `mail_chars` | 6000 | 500 to 30000 | how much of an opened mail |
| `mail_newsletters` | promotions, social, forums | | Gmail categories that never start a run. `updates` is possible too |
| `mail_skip_senders` | empty | | addresses or domains it never sees, not even in a search |
| `mail_ignore_after` | 3 | 0 to 50 | after this many unopened mails in a row a sender no longer starts a run. 0 turns this off |

`mail_ignore_after` is about senders: when no run opened any of their last mails, they no longer start one. Their mail still shows up in runs that start for another reason, and the first one a run opens resets the count.

`mail_query` only decides what counts as new. A run can still find other mail by searching. To keep mail out completely, use `mail_skip_senders`.

## Calendar

| Setting | Default | Range | |
|---|---|---|---|
| `google_calendar` | false | | read Google Calendar |
| `skip_calendars` | empty | | Google calendars to leave out, by name |
| `phone_calendar` | true | | read the calendar on the phone, if the Hermes app shares it |
| `phone_reminders` | true | | the same for reminders |

## Hindsight

| Setting | Default | Range | |
|---|---|---|---|
| `hindsight` | true | | use it if it is set up |
| `late_thoughts` | true | | pick up Thoughts written after a chat had ended |
| `hindsight_url` | empty | | empty uses the address of the memory plugin |
| `hindsight_bank` | empty | | empty uses the bank of the memory plugin |

## Access

| Setting | Default | Range | |
|---|---|---|---|
| `skip_sources` | cron, subagent, oneshot, a2a, api_server, tool | | kinds of chats it never reads. Add `discord` or `telegram` if others write there |
| `extra_profiles` | empty | | names of [other Hermes profiles](profiles.md) to follow up too |
| `blocked_tools` | empty | | tools a run may not use: `web_search`, `web_extract`, `afterthought_github`, `afterthought_memory`, `afterthought_chats`, `afterthought_mail` |
| `extra_tools` | empty | | more tools a run may use. This opens the read-only guard, so only add tools that cannot change anything |
| `gh_config_dir` | empty | | only if `gh` is signed in with its own `GH_CONFIG_DIR` |
| `timezone` | empty | | for example `Europe/Berlin`. Empty uses the one of Hermes. Quiet hours, daily limits and the idea hour follow it |

## Your own instructions

`extra_instructions` is added to the task of every run. It shapes what a run looks for and how it writes, and cannot give it more rights. What you never want to hear is better off as a [rule](daily-use.md#rules), because every note is checked against those. Some that work well as a start:

- Write in German, informal.
- Keep notes to two sentences.
- Ideas only about the house and the garden.
- Tell me about every reply from my landlord.

## Which model

Runs use the model your cron jobs use. To pin a cheaper one: `hermes cron edit <id> --model <model> --provider <provider>`, with the id from `hermes cron list`. The source check follows the run. To give it a model of its own, look for "Afterthought source check" under `hermes model` → *Configure auxiliary models*.

## Fixed on purpose

These protect you, so there is no setting for them:

- a run can only read, unless you add tools yourself
- a note needs a source that was opened in the same run
- links and codes are taken out of mails, and mails about signing in stay closed
- after reading mail or a calendar, a run only opens pages from a search or sites you named
- no more notes on a topic you answered with `stop`. If you change your mind, `/afterthought <number> used` on that note takes it back
