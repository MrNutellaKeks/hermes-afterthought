# How it works

Two cron jobs do everything. `afterthought-think` decides what is worth saying, `afterthought-speak` decides when to say it.

```
every 30 min   anything new, due, or time for an idea?     no model, no cost
      │ yes
      ▼
   a run       reads, looks things up, offers a note       your cron model
      │
      ▼
   checks      backed by a source this run really opened?
      │        already said, reworded, muted, turned down before?
      │        does that source really say so?               one small call
      ▼
every 10 min   quiet hours, daily limit, gap, are you mid-chat?
      │        have you talked since? then a run reviews the note first
      ▼
   your chat
```

All numbers on this page are defaults. Each of them is a [setting](settings.md), and a [level](settings.md#start-here) changes the most important ones at once.

## Words used here

| | |
|---|---|
| **Run** | one time the model works. Everything around it is plain code |
| **Thread** | one thing that keeps moving after a chat has ended: a promise, a postponed decision, a pull request, a date |
| **Note** | a message to you. It is offered by a run, checked, and sent later |
| **Source** | what a note is based on: a chat, a page, a mail, an issue, your memory. It stands below every note |

## 1. A script checks whether there is anything to do

It runs at :07 and :37 and costs nothing. It wakes the model for one of these reasons, in this order:

1. a thread is due, or an earlier run ended before it had answered every [open point](#open-points)
2. it is the first check of the day, and Hindsight or a calendar is connected (the look ahead)
3. new mail has arrived that is not a newsletter, and the last look was at least three hours ago
4. a chat with new messages from you has been quiet for 20 minutes
5. it is past 15:00 and today's idea is still missing

It does nothing in quiet hours, during a pause, while another run is working, or after 12 runs in a day.

## 2. A run reads and looks things up

There are two kinds.

### A follow-up run

It gets everything new at once, whatever woke it:

- the new part of up to six finished chats, from [other profiles](profiles.md) too if you add them. On the very first run that goes back seven days
- the threads that are due, and a list of the open ones
- new mail, by sender and subject
- on the first run of a day, the next three days: your calendars, and the [open points](#open-points) Hindsight names
- Thoughts from Hindsight that came too late for their chat
- the notes of the last three weeks with your reactions, and the ones still waiting to be sent

Then it looks things up, puts its threads in order, takes back waiting notes that are no longer true, and may offer a note.

#### Open points

Once a day Hindsight is asked what is coming up and what is still open: dates, promises, things waiting on someone, choices you still owe. Each point of the answer gets a number, and the run cannot finish before it has given every one an outcome:

| Outcome | What code checks |
|---|---|
| followed by a thread | the thread is open and has a time to look again |
| a note | the note was queued in this run |
| settled | the run opened a chat, page or issue that shows it. Memory alone does not count, it is often behind |
| dropped | there is a reason |

`/afterthought why` lists them all. A due thread cannot be passed over either: it is closed or gets a new time.

A run that leaves something out is sent back twice. What is still unanswered then goes to the next run, and so do the points of a run that died. After three runs a point is given up, and `/afterthought why` says so. Later runs see how similar points ended, so the same one does not cost the same work every day.

A thread without a time to look again comes up after a week. One with a due date also comes up the day before.

### An idea run

It starts from what Hindsight knows about you, the titles of your chats from the last two weeks, and its earlier ideas with your reactions. An angle gives it a direction. The seven built-in ones take turns:

- something new in the world that changes one of your projects
- a chore you keep doing by hand
- two things you have that would be better connected
- a wish you once voiced and never came back to
- a risk in a project that nobody has looked at
- something outside work
- a simpler way to get what a project is trying to do

It collects about five candidates, drops what you already have or turned down, and researches the best one or two. It often ends without an idea.

### What it can look up

| | |
|---|---|
| Web search and pages | up to 25 in one run |
| Your earlier chats | a search of its own, see below |
| Hindsight | if connected |
| GitHub | repositories, issues, pull requests, through your `gh` |
| Gmail | search and read, if connected |

Hermes' own `session_search` returns whole stretches of a chat, tool calls included, which was most of what a run had to read. The search used here returns up to six chats with one or two short quotes each, and a run opens the one it needs. Replaying 32 real searches, the results shrank from 559,000 to 88,000 characters.

## 3. The note is checked

The model only offers a note. Plain code refuses it when

- its source was not opened in that same run
- it repeats a note from the last 45 days
- you muted the topic, or answered `stop` to it
- three notes are already waiting
- it is a second reminder on the same thread, or more than one reminder that day
- it names a weekday that does not belong to its date, like "Friday, 26 December 2026", which is a Saturday

That proves a source was read, not that the note got it right. On its second day it presented a tool as new that had been out for months. So a note that passes goes to a second, small model call. It sees only the note, the source and a few passages of what else was read, and answers three questions: what does the note present as new, which date do the texts give for that, and which statement do they not support?

A long source is cut for this check. Code makes sure that the passages with the dates and times of the note are in it, whatever way they are written there: "3 pm" is found as "15:00" or "15 Uhr". In a test with made-up mail, a right departure time from the middle of a long text was held back five times out of five without this, and never with it. Names of days and months are understood in English and German, dates like 2026-12-26 and 26.12. in every language.

Code draws the conclusion: no date, or one older than 30 days, and the note is held back. The run gets the reason and may correct the note. After three failed notes a run sends no more.

In a test with five real notes and three written for it, three tries each, it was right 24 out of 24 times, and it caught the note from day two every time. That is a small test on one model, and I tuned the questions on these same notes. It cannot catch what the source itself gets wrong, and it does not judge what a note says about you. If the check itself cannot run, the note goes out unchecked and `/afterthought` says so.

### Kinds of notes

They are sent in this order when several wait:

| Kind | |
|---|---|
| `heads_up` | a date or a change you must know about |
| `answer` | a question of yours that stayed open |
| `prepared` | a step that is ready for your yes |
| `follow_up` | news on something running |
| `reminder` | something that waits for you alone and has been lying for three days or longer. Once per thread, one a day |
| `idea` | something new for you |

## 4. A second script sends it

One note at a time, at least 90 minutes apart and at most three a day. It waits until your last message is ten minutes old, but no longer than three hours. If you have chatted since the note was written, a follow-up run looks at the note again first and can withdraw it. Notes expire after 36 hours. A failed delivery is retried once.

Five notes in a row without a reaction lower the limit to one a day.

## Your reaction

Answer a note as you would answer a person. The assistant has the note in its context, helps you with it, and records one of four reactions: `used`, `known`, `outdated` or `stop`. Later runs see them.

Often you do not answer a note but simply do what it says. So a run also looks for that in the chats it reads. It has to quote your words, and code checks that you wrote them in that chat after the note was sent. Only `used`, `known` and `outdated` can be found this way. The reaction then shows the quote, and what you say yourself always replaces it.

After `stop` there are no more notes on that topic.
