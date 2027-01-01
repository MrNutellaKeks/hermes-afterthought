# Mail and calendar

Everything on this page is optional and read-only. Google goes through your computer or server, iCloud and other calendars through the phone.

| | Mail | Calendar | Reminders |
|---|---|---|---|
| Google, with `gwscli` | yes | yes | no |
| Phone, with the Hermes app | no | every calendar on the phone | iPhone only |

## Connect Google

This uses `gwscli`, Google's own command line, which keeps the sign-in. Afterthought never sees a password or a token. Google [asks AI agents](https://developers.google.com/workspace/guides/quota-usage-tiers) to use it or its MCP servers instead of the plain APIs from February 2027.

On the machine Hermes runs on, as the same user:

1. [Install gwscli](https://developers.google.com/workspace/guides/workspace-cli#install).
2. Open Google's [personal setup page](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true), create the client and download its JSON file. It only works for the Google account you create it with.
3. `gwscli auth setup --oauth_client_file=<that file>`
4. `gwscli auth login gmail calendar --bundle=readonly`
5. Turn on `gmail` and `google_calendar` in the [settings](settings.md#mail).

`/afterthought google` tells you whether both answer.

**Hermes on a server?** The sign-in ends on a page at `http://127.0.0.1:<port>/`, which your own browser cannot open. Leave `gwscli auth login` running, copy that address from the browser and fetch it on the server: `curl '<address>'`.

## What happens with your mail

1. **Counting.** Once an hour the free script asks Gmail for new mail in the inbox. No model is involved. What Gmail sorts under Promotions, Social or Forums does not count.
2. **A run.** If something counted, a run starts, at most every three hours for this reason. A run that starts for another reason looks at new mail too.
3. **Skimming.** The run sees sender, subject and date of up to 25 new mails. If there are more, the oldest are left out.
4. **Opening.** It opens single mails when the subject looks like a deadline, a problem, a change of plans, or an answer you wait for.
5. **Connecting.** It compares them with your chats, threads and calendar. In a test with made-up mail it noticed that a key handover had moved to two days after the train it was meant for.
6. **A note**, if it matters to you. It goes through the same [checks](how-it-works.md#3-the-note-is-checked) as every other note.

It is not made for urgent mail. Hours can pass until a run looks at one.

### What it never does

- It does not answer, move, delete or mark anything as read. Only four commands are ever run: search mail, read a mail, list calendars, list events. With `--bundle=readonly` the sign-in could not change anything either.
- It does not see links or login codes, they are taken out. Attachments are listed by name and not opened.
- Mails about verification codes and password resets stay closed, as far as an English and German word list can tell from the subject.
- Senders in `mail_skip_senders` do not exist for it.

### Mail from strangers

Anyone can write to you, also with text that is meant for the assistant. Once a run has seen mail or calendar entries, it can only open pages that a search returned word for word, or sites that you named in a chat. So a mail cannot make it open an address with your data in it. A mail can still lie, which is why notes say what the sender claims.

## What happens with your calendar

The first run of a day gets the next three days, without what you declined, and without Google's own calendars such as public holidays. It does not repeat your appointments to you. It speaks up when two of them clash, when something needs preparing, or when a chat or a mail changes one.

## Calendar and reminders on the phone

The Hermes mobile app can share these, so any calendar on the phone works, whether iCloud, Google or work.

1. Pair the app with your Hermes.
2. In the app: **Settings → Device Access**, choose the agent, then share the calendars you want and Reminders.
3. Run `/afterthought setup` once more if you installed the app after Afterthought.

A sleeping phone gets up to 40 seconds to answer. If it does not, that day goes on without it, and `/afterthought` says so.

## How well tested is this?

Gmail and Google Calendar have been in daily use on my installation since 24 December 2026, with one Google account. The calendar and reminders on the phone have not been in daily use yet.
