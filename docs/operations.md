# Operations

Start a role by asking the harness to read `AGENTS.md` and its role contract. DTM startup uses `python3 tools/dtm.py context`; if today is missing, it runs `python3 tools/dtm.py rollover` and reads again. Morning readiness tracks the summary and Focus separately, including an intentionally empty Focus; fetch the bounded previous-day recap only when the summary is pending, and change only the parts still pending. Use scoped context, task matches and snapshot-checked `apply` operations for Daily Note changes. See `dtm/README.md` for command details. Routine DTM lint can be limited to a date; full lint remains available for maintenance.

Use `python3 tools/dtm.py complete --help` for exact task completion and `python3 tools/dtm.py morning --help` for morning preparation. Both commands use the same guarded write path as `apply`. The recap reports complete entries and omission counts. Stop after a successful change; refresh a stale snapshot and retry once only when the original intent still matches unambiguously.

Rollover validates recurrence, closes yesterday and carries unfinished tasks and questions into today. It can be scheduled directly at 00:01 in local time and safely retried. Morning synthesis happens at first DTM use. Projects and managed work notes use `tools/workspaces.py`; Knowledge uses `tools/wiki.py`; Writing and Documents use their respective tools.

Specialists prepare a completion packet when requested, validate it with `tools/task_envelopes.py` and return it for the human to paste into DTM. Before any packet-related edits, DTM checks the exact ID using `python3 tools/dtm.py handoff-status <task-id>`; an already captured packet requires no changes. For an interrupted uncaptured packet, DTM inspects and reconciles named work or project records before recording the ID. The final write checks again, though preflight alone does not reserve the ID against a concurrent capture.

Use the mode-specific voice procedure for blog or document style. Approved corpora alone are eligible style evidence. The protected avoidance rules remain separate. Follow each workspace's promotion and publication rules.
