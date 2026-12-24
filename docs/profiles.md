# Several Hermes profiles

Afterthought reads the chats of the profile it runs in. If you also use other profiles on the same machine, for example one for work, it can follow up on those too:

```bash
hermes config set plugins.entries.afterthought.settings.extra_profiles '["work", "research"]'
```

Install and set up Afterthought in one profile only, usually your main one. All notes arrive in the chat you chose there. If Afterthought runs in a named profile, `default` stands for the main one.

`/afterthought` then has a line for each:

```
Profile work: 41 chats. Hindsight: https://hindsight.example.org, bank work, 1203 memories.
Profile research: 12 chats. Hindsight: none.
```

## What changes

| | |
|---|---|
| Finished chats | from all of them. A run still reads six at a time, the newest first |
| Chat search and titles for ideas | in all of them |
| "Are you mid-chat?" | a chat in any of them counts |
| Hindsight | every bank is asked, see below |
| Notes | name the profile: `💬 work · Release plan` |
| Settings, quiet hours, limits, mail, calendar | the ones of the profile Afterthought runs in |

## Hindsight

Each profile is asked by its own `hindsight/config.json`, with the key from its own secrets. A profile without that file has no memory here, even if it inherited an address and a key.

- `hindsight_url` and `hindsight_bank` are only about the profile Afterthought runs in.
- If a profile has no key of its own, the main one is used, but only for the same server.
- Two profiles that share a bank are asked once.
- A bank template that only uses `{profile}` works. With other placeholders, the `bank_id` in the file counts.
- The long questions go to all banks at the same time, searches go to one after the other. Each bank costs one more long question a day, and one more for ideas.
- In embedded mode, the daemon of another profile is started for the question of the day, for ideas and when a run searches memory. It is not started just to look for late Thoughts, so those can take until the next day.

## Only add profiles that are yours

A run treats what stands in these chats as your own words. If other people write in a profile, a bot for a community for example, they could influence what you get to read. Leave such a profile out, or add its platform to `skip_sources`, which counts for all profiles.

Everything you add also goes to the model that runs Afterthought. If you keep a profile separate for privacy, leave it out.

## How well tested is this?

It is new in 0.4. Reading was tested on one machine with three more profiles, and a whole run with made-up chats in two profiles. Embedded mode with several daemons has only been tested against a stand-in.
