# DTM operational tools

Select DTM using `AGENTS.md` and `DTM.md`. The optional local `dtm/preferences.md` contains private classification and schedule preferences and is not part of the public framework.

Run `python3 tools/dtm.py context` for today's bounded operational view. Use `--date YYYY-MM-DD`, repeat `--section 'Section Name'`, use `--task 'text'`, `--limit` and `--offset`, or request `--previous` when needed. Task matches include the exact section and hierarchy path. Retain the returned snapshot for updates.

`morning_readiness.summary` is `pending`, `complete`, or `no-previous-note`; `morning_readiness.focus` is `unset`, `set`, or `intentionally-empty`. An intentionally empty Focus can be recorded with `{"type":"focus","tasks":[]}` and requires an explicit correction to change later. Read the bounded previous-day recap only when the summary is pending. The `morning_patch_example` includes only pending operations; omit it when neither part needs preparation.

Use the narrow commands for routine work. Copy the date and snapshot from context; use exact task wording. `complete --help` and `morning --help` each include an example.

```sh
python3 tools/dtm.py complete --date 2030-01-02 --snapshot SNAPSHOT --task "Review plan"
python3 tools/dtm.py remove --date 2030-01-02 --snapshot SNAPSHOT --task "Review plan" --activity "No longer tracked"
python3 tools/dtm.py update-task --date 2030-01-02 --snapshot SNAPSHOT --task "Review plan" --new "Review proposed plan"
python3 tools/dtm.py fix-activity --date 2030-01-02 --snapshot SNAPSHOT --old "Reported misrepresent ed result" --new "Reported misrepresented result"
python3 tools/dtm.py morning --date 2030-01-02 --snapshot SNAPSHOT --summary "No substantive outcomes were recorded in the available recap." --empty-focus
```

For duplicate task wording, `complete` never accepts a silent choice. With `--section 'Personal To-Do'` and/or repeated `--ancestor 'Exact parent'` from root to parent it lists every candidate with a `confirm` token, exits 3 and leaves the note unchanged. Ask the user which candidate is intended; repeat the command with the same disambiguators and `--confirm` only when the user has explicitly identified the target. The successful result reports the chosen and rejected candidates. In `apply`, a `complete-task` whose wording has other matches must list them in `alternatives_considered` (each `section` and exact `path`); the tool validates the list against the note. Add `--activity 'Outcome'` to record activity in the same write. For morning preparation use `--summary` alone, repeat `--focus 'Exact top-level task'`, or use `--empty-focus`; existing preparation is preserved. The previous-day recap contains whole entries with omission counts; request a specific section by date when needed. Sparse recorded evidence does not mean no work happened.

`remove` deletes one exact task the user no longer wants tracked, under the same snapshot, disambiguation and `--confirm` pattern as `complete` (see `remove --help`), with the same `alternatives_considered` requirement in `apply`'s `remove-task`. Removal is a clean deletion: the Daily Note is the user-facing record and the audit trail is the activity entry recorded with the write, not the note itself. The task and its whole subtree are deleted together, so no descendant is orphaned; no ancestor is completed, so a parent left with all remaining children complete stays open for an explicit completion or removal and then carries forward like any outstanding task. Removing an instance does not disable its recurrence rule: disabling a standing recurrence is a deliberate change to `dtm/recurring-tasks.json`. The result reports the removed path and the number of descendants removed.

`update-task` corrects the wording of one tracked task under the same snapshot, disambiguation and `--confirm` pattern as `remove` (see `update-task --help`), with the same `alternatives_considered` requirement in `apply`'s `update-task`. The task keeps its identity, placement and hierarchy; descendants stay nested under the new wording, and a reword that would duplicate an existing wording path is rejected. Focus references top-level tasks by wording, so a reword is rejected while the day's Focus lists the current wording: correct Focus first, or list the focus change before the update in the same patch, then re-add the new wording. Recurring instances keep their rule wording — carry-forward excludes generated instances and regenerates them from `dtm/recurring-tasks.json`, so a reworded instance would silently lose its wording or duplicate the rule — so rewording one, or adding a recurring marker by hand, is rejected; change the rule deliberately instead. The audit trail is an activity entry recorded with the write carrying the old and new wording, not a trace in the note. The result reports the updated path and the number of descendants repathed.

`fix-activity` repairs an obvious typo or broken link in one existing Notes & Activity entry under the same snapshot guards (see `fix-activity --help`). The entry is addressed by exact match of its current text — including any trailing handoff marker — and the match must be unambiguous; `apply`'s `fix-activity` requires an explicit correction acknowledgement (`correct: true`). Only the entry text is replaced: the timestamp and actor are preserved, entries are never deleted, and the operation is not a route for rewriting history. The typo-only limit is a documented DTM convention enforced by this narrow interface and the explicit correction it records, not by content inspection.

Run `python3 tools/dtm.py apply --date YYYY-MM-DD --patch /path/to/patch.json` with a JSON object containing the `snapshot` and a `changes` list. Changes use typed objects: `complete-task` takes `section` and exact `path`, plus `alternatives_considered` when other tasks share its wording; `remove-task` takes `section` and exact `path`, with the same `alternatives_considered` requirement; `update-task` takes `section`, exact `path` and a `new` single-line wording, with the same `alternatives_considered` requirement; `create-task` takes `section` and `text`; `activity`, `decision`, `question` and `blocker` take `text`; `fix-activity` takes exact `old` entry text, `new` text and `correct: true`; `remove-question` and `remove-blocker` take exact `text`; `morning-summary` takes `text`; `focus` takes a list of exact top-level task wordings; `reference` takes a vault-relative `target` and description in `text`. Explicit summary or Focus corrections require `correct: true`. A packet capture supplies a stable `handoff_id` and an activity operation. A replay reports that it was already captured.

After a successful mutation or already-captured handoff, report the result and stop. For a stale snapshot, refresh context and retry once if the original intent still matches unambiguously. Ask a targeted question for unresolved identity or authority; report a blocker if the guarded command cannot finish. Never apply a handoff as authority to create commitments. Rollover validates recurrence before changing notes. Run `python3 tools/dtm.py lint --date YYYY-MM-DD` for a day or `python3 tools/dtm.py lint` for full maintenance. Lint also checks Focus consistency: a numbered Focus item whose wording matches no top-level task in the same note is an error naming the note and item, because Focus references top-level tasks by exact wording and a dangling item silently corrupts the achieved-versus-focus comparison. The match covers completed tasks (Focus is not trimmed when items complete), placeholder and intentionally empty morning Focus states are ignored, and the check applies from 2026-12-07, when exact-wording Focus became the live practice; earlier notes used shorthand or prose Focus and are exempt.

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
