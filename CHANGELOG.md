# Changelog

After an update, run `/afterthought setup` once more.

## Unreleased

- A note whose check could not run is held back instead of going out unchecked. Setup now tries the check and tells you if it does not work with your model ([#3](https://github.com/MrNutellaKeks/hermes-afterthought/pull/3), thanks to @bruvv).
- `hermes afterthought now` works in Docker, where Hermes names a launcher that is not there ([#4](https://github.com/MrNutellaKeks/hermes-afterthought/pull/4), thanks to @bramv101).

## 0.8.1 (1 January 2027)

- `gh` no longer gets Hermes' other keys, only its own sign-in.
- The Hindsight key is only taken from `HINDSIGHT_API_KEY`, no longer from the file of the memory plugin. If yours is only there, `/afterthought` tells you to set it.
- What it reads from the environment is declared in `plugin.yaml`.
- New documentation: getting started, daily use, and this changelog.

## 0.8 (1 January 2027)

- **Drafts.** What a note would only have offered is already written and attached: a letter, a config, a comparison. Nothing is carried out before your yes.
- **Rules.** "Concerts only within 100 km", said once, holds for every later note.
- A new reaction, `no`: not this one, but the topic stays.
- A run cannot end while work it has prepared would be lost.

## 0.7 (30 December 2026)

- Watches things for you: "tell me when that pull request is merged".
- Looks into cron jobs and pull request checks that stay broken. If no model can run, plain code tells you.
- "Later" as an answer brings a note back.
- Ideas that were dropped before need a reason to come up again.
- Senders whose mails nobody needed no longer start a run.

## 0.6.1 (29 December 2026)

- The cron scripts find their home when `scripts/` is a link ([#2](https://github.com/MrNutellaKeks/hermes-afterthought/issues/2)).

## 0.6 (24 December 2026)

- Every open point Hindsight names gets an answer, and `/afterthought why` shows it.
- Notices when you act on a note in another chat.

## 0.5 (24 December 2026)

- Levels: `quiet`, `normal`, `active`.
- A pause that ends by itself, and other quiet hours at the weekend.
- Code checks that weekdays fit their dates.

## 0.4 (24 December 2026)

- Follows up on the chats of other Hermes profiles ([#1](https://github.com/MrNutellaKeks/hermes-afterthought/issues/1)).
- Every limit is a setting, and there is a documentation.

## 0.3 (24 December 2026)

- Gmail and Google Calendar, and the calendar and reminders of the phone.

## 0.2 (23 December 2026)

- A second model call compares each note with its source.
- A chat search of its own that reads far less.

## 0.1 (22 December 2026)

- First version: threads, notes, one idea a day.
