# Development

No dependencies beyond Hermes and the standard library.

```bash
python -m unittest discover -s tests
hermes plugins validate . --install-deps
```

CI runs the tests on Python 3.11 and 3.14. They never touch the machine they run on: they use a temporary home, a stand-in for `gwscli`, a stand-in for `gh`, and a small fake Hindsight server.

## Where things are

| File in `afterthought_core/` | |
|---|---|
| `settings.py` | every setting with default and range |
| `ticks.py` | the two cron scripts |
| `gate.py` | plain code that decides when to think, what may be said and when to send it. No model, no network |
| `brief.py` | what a run gets to read, and its instructions |
| `tools.py` | the tools of a run, and the hook that blocks everything else |
| `check.py` | the second look at a note: source, draft and rules in one small call |
| `drafts.py` | work done ahead, as files |
| `rules.py` | what the user laid down for every note |
| `points.py` | open points: splits an answer into them, and checks what a run says about each |
| `watch.py` | what the user asked to be told, and notes they put off |
| `failures.py` | failed cron jobs and checks, found without a model |
| `moments.py` | finds dates and times in a text: does the weekday fit, which passages does the source check need |
| `chats.py` | reads one `state.db` |
| `profiles.py` | the same for all profiles, and the names they carry |
| `hindsight.py`, `github.py`, `google.py`, `mail.py` | one file per service |
| `store.py` | the database: threads, notes, rules, runs |
| `commands.py`, `jobs.py` | `/afterthought`, and the cron jobs it creates |

## Rules the code follows

- **A run only reads.** New tools need to be read-only by construction, not by instruction. The one thing it writes is text in the drafts folder of this plugin.
- **A rule of the user only takes away.** Nothing may read a limit or a permission from one.
- **Code decides, the model proposes.** If a rule can be checked in code, it goes into `gate.py`, not into the prompt.
- **A service that is down never stops a run.** Its trouble is stored and shown by `/afterthought`.
- **Every source has a ref** (`chat:<id>`, `mail:<id>`, `github:<repo>`, a URL). A note must name one that was read in the same run. From another profile it carries the name: `chat:work/<id>`.
- **Text from strangers** (mail, invitations) marks the run, and `tools.py` then limits which pages it may open.
- **No chat text in the cron prompt.** Hermes scans prompts and would block a run over a quoted sentence. A run fetches its material with `afterthought_begin`.

## Adding a setting

Add it to `Settings` in `settings.py`, to `config_schema` in `plugin.yaml` in the same order, and to [settings.md](settings.md). A test fails while one of the three is missing or shows another default or range. Add a line to the [changelog](../CHANGELOG.md) too.

## Hermes' Python SDK

The plugin still uses `register(ctx)`. From 31 January 2027 the Hermes plugin catalog only takes plugins that use `hermes_sdk`. Most of what is needed here exists there. Two things are missing so far:

- a cron job with a script in front of the model, which is what makes the checks every 30 minutes free, and a job without a model, which sends the notes. `services.cron.create` offers neither
- the chats and secrets of other profiles, for `extra_profiles`

## Trying a whole run

`hermes afterthought now` starts one on your own data. To try it on made-up data, point `HERMES_HOME` at an empty folder with its own `config.yaml`, copy the plugin into its `plugins/`, and fill a `state.db`. The first `hermes` command there should finish before you start the next one.
