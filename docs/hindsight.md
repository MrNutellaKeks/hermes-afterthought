# Hindsight

[Hindsight](https://hindsight.ai) is a memory server. Afterthought works without it, but knows less.

| | With Hindsight | Without |
|---|---|---|
| Reads finished chats, keeps threads, follows up | yes | yes |
| One idea a day | starts from what Hindsight knows about you: projects, devices, wishes, habits | starts from your chat titles and searches your old chats |
| Asks once a day what is coming up and [still open](how-it-works.md#open-points), and answers every point | yes | no. Threads and reminders come from the chats it reads |
| Mail and calendar | yes | yes |
| Picks up late [Thoughts](https://hindsight.ai/oss/blog/2026/12/22/thoughts) | yes, server 1.4 or newer | no |
| Looks things up during a run | long-term memory and old chats | old chats |

## With Hindsight

If you use the Hindsight memory plugin, there is usually nothing to set up. Afterthought reads the server address and the bank from `~/.hermes/hindsight/config.json` and the key from `HINDSIGHT_API_KEY`. A key that stands in the file is not used. If yours is only there, set the variable too: `hermes config set HINDSIGHT_API_KEY <key>`.

`/afterthought` shows what it found and whether it answers:

```
Hindsight: https://hindsight.example.org, bank me, 8174 memories.
```

If the number is 0 or the bank is not yours, set `hindsight_bank`. It also tells you when the last long question got no answer. Those questions make the look ahead and give ideas their starting point, and they are slow: on a small server with 8,000 memories one took over two minutes.

| Your setup | What to do |
|---|---|
| Hindsight Cloud | nothing |
| Own server, address in the file or in `HINDSIGHT_API_URL` | nothing |
| Embedded mode (`local_embedded`) | nothing. The daemon stops when idle, so a run starts it again when it needs it. So far only tested against a stand-in, not a real daemon: please report how it goes |
| A bank template with nothing but `{profile}` | nothing |
| Another bank template, or several banks | set `hindsight_bank`. Afterthought reads one bank per profile |
| Several Hermes profiles | see [Several Hermes profiles](profiles.md) |

If Hindsight is down or takes longer than four minutes, a run carries on without it. `hindsight: false` leaves it out altogether.

## Thoughts and Afterthought

**Thoughts** is a feature of the Hindsight plugin. It speaks up *while* the agent works, and it talks to the agent. Afterthought works *between* chats and talks to you.

A thought that was written after a chat had ended reaches nobody, so Afterthought picks it up. To turn Thoughts on you need a Hindsight 1.4 server, plugin version 2.1 or newer, and `"thoughts": true` in the same file.

## Without Hindsight

Nothing to set up. Your chats are all it knows, so:

- Ideas get better with more history. On a fresh Hermes with a handful of chats, expect weak ones, or turn them off with `idea_hour: -1` for the first weeks.
- Old chats you delete are gone for Afterthought too.
- Dates come from chats it has read, and from mail and calendar if you connect them.
- Idea runs may cost more, because it has to search your chats for what Hindsight would have told it.

I use Afterthought with Hindsight every day. Without it there have only been test runs, on a copy of a real chat history and on made-up chats. If something is off in daily use, please [tell me](https://github.com/MrNutellaKeks/hermes-afterthought/issues).
