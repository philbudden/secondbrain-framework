# DTM operational tools

Select DTM using `AGENTS.md` and `DTM.md`. The optional local `dtm/preferences.md` contains private classification and schedule preferences and is not part of the public framework.

Run `python3 tools/dtm.py context` for today's bounded operational view. Use `--date YYYY-MM-DD`, repeat `--section 'Section Name'`, use `--task 'text'`, `--limit` and `--offset`, or request `--previous` when needed. Task matches include the exact section and hierarchy path. Retain the returned snapshot for updates.

`morning_readiness.summary` is `pending`, `complete`, or `no-previous-note`; `morning_readiness.focus` is `unset`, `set`, or `intentionally-empty`. An intentionally empty Focus can be recorded with `{"type":"focus","tasks":[]}` and requires an explicit correction to change later. Read the bounded previous-day recap only when the summary is pending. The `morning_patch_example` includes only pending operations; omit it when neither part needs preparation.

Use the narrow commands for routine work. Copy the date and snapshot from context; use exact task wording. `complete --help` and `morning --help` each include an example.

```sh
python3 tools/dtm.py complete --date 2030-01-02 --snapshot SNAPSHOT --task "Review plan"
python3 tools/dtm.py morning --date 2030-01-02 --snapshot SNAPSHOT --summary "No substantive outcomes were recorded in the available recap." --empty-focus
```

For duplicate task wording, add `--section 'Personal To-Do'` and/or repeat `--ancestor 'Exact parent'` from root to parent. Add `--activity 'Outcome'` to record activity in the same write. For morning preparation use `--summary` alone, repeat `--focus 'Exact top-level task'`, or use `--empty-focus`; existing preparation is preserved. The previous-day recap contains whole entries with omission counts; request a specific section by date when needed. Sparse recorded evidence does not mean no work happened.

Run `python3 tools/dtm.py apply --date YYYY-MM-DD --patch /path/to/patch.json` with a JSON object containing the `snapshot` and a `changes` list. Changes use typed objects: `complete-task` takes `section` and exact `path`; `create-task` takes `section` and `text`; `activity`, `decision`, `question` and `blocker` take `text`; `remove-question` and `remove-blocker` take exact `text`; `morning-summary` takes `text`; `focus` takes a list of exact top-level task wordings; `reference` takes a vault-relative `target` and description in `text`. Explicit summary or Focus corrections require `correct: true`. A packet capture supplies a stable `handoff_id` and an activity operation. A replay reports that it was already captured.

After a successful mutation or already-captured handoff, report the result and stop. For a stale snapshot, refresh context and retry once if the original intent still matches unambiguously. Ask a targeted question for unresolved identity or authority; report a blocker if the guarded command cannot finish. Never apply a handoff as authority to create commitments. Rollover validates recurrence before changing notes. Run `python3 tools/dtm.py lint --date YYYY-MM-DD` for a day or `python3 tools/dtm.py lint` for full maintenance.

Before any packet-related edit, run `python3 tools/dtm.py handoff-status <task-id>`. This returns only `already-captured` or `not-captured`. If captured, make no edits. If uncaptured after a previous interruption, inspect named project or work records and reconcile only missing changes before recording the handoff activity. The `apply` replay check also guards the final write; preflight alone does not reserve the ID against a concurrent capture.

Example when both the summary and Focus are pending:

```json
{"snapshot":"<snapshot from context>","changes":[{"type":"morning-summary","text":"A summary grounded in yesterday's recorded activity."},{"type":"focus","tasks":["Exact top-level task wording"]}]}
```

When Focus is already set or intentionally empty, record only the pending summary:

```json
{"snapshot":"<snapshot from context>","changes":[{"type":"morning-summary","text":"A summary grounded in yesterday's recorded activity."}]}
```

When the summary is complete or there is no previous note, and Focus is unset, use only the `focus` operation. Use an empty `tasks` list if there is no appropriate priority.

Optionally set the IANA local timezone in the private `dtm/settings.json`, for example `{"timezone":"Europe/London"}`. If absent, the tool uses the machine's local timezone. Local settings are not exported.
