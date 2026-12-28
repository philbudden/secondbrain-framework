# SecondBrain

SecondBrain is a Git-free personal knowledge and operational vault. Portable
Markdown contracts and deterministic Python tools support explicitly selected
roles; you supply the harness, model and inference backend.

## Selecting a role

Shared governance lives in [AGENTS.md](AGENTS.md); each role has its own
contract. Select one role explicitly by name or contract path at the start of
a session. A role change requires explicit selection, and a scoped task within
a role does not load a second contract. The installed `roles/` directory is
the authoritative list of available specialists. Core provides Digital
TeamMate (DTM), Knowledge, Daily Notes, Projects, Work and the wiki; Coding,
Research, Writing and Documents are optional capability modules selected at
installation.

## Where to start

- [[start-here|Start Here]] — session-start navigation to the current Daily
  Note, workspace indexes, wiki navigation and the system log.
- [AGENTS.md](AGENTS.md) — shared governance.
- [DTM.md](DTM.md) — the DTM contract: Daily Notes, tasks, projects and
  operational records.
- [[log|SecondBrain Log]] — append-only history of vault operations.
- [[wiki/overview|Wiki Overview]] — knowledge-base starting point.

## Onboard an agent harness

SecondBrain's contracts, governance, portable skills and tools are the source
of truth; no particular harness or model is required. Use an agent in your
chosen harness to integrate the framework with its native capabilities. An
example prompt:

```text
Integrate this SecondBrain vault with the agent harness and execution
environment available in this session.

Read the shared governance in AGENTS.md, the portable skills and the Python
tools. Select an integration-appropriate role explicitly as the governance
requires, and load other role contracts and resources only as the assigned
work needs them. Configure the installed specialist roles from their existing
canonical definitions; do not duplicate or redefine them. Expose the portable
skills using the harness's native capabilities. Reinforce the governance
through native permissions wherever supported, and explain the limits of those
controls. Never place credentials or personal data in the vault or in this
prompt.

Preserve the guarded Daily Note interface: only an explicitly selected DTM
session may mutate Daily Notes, except the scheduled mechanical rollover, and
DTM must use its guarded commands (tools/dtm.py) rather than direct file
operations. Do not modify Daily Notes or run the Daily Rollover during this
integration.

Schedule the Daily Note rollover following the installed definition
automation-definitions/dtm-daily-rollover.json: python3 tools/dtm.py rollover
daily at 00:01 in the local timezone, using the scheduling mechanism available
in this environment. Validate the scheduling configuration without running the
rollover, and report how to change or remove it.

Validate the integration non-destructively: python3 tools/components.py lint
and the lint of each installed domain tool must pass. Report the configuration
changes, enforcement boundaries, validation results and any limitations.
```

## Daily work

The DTM maintains Daily Notes in `daily/` and operational records in
`projects/` and `work/`, mutating them only through its guarded tools:

```sh
python3 tools/dtm.py context
python3 tools/dtm.py rollover
python3 tools/dtm.py lint --date YYYY-MM-DD
```

To build the wiki, place a source in `raw/` and ask the Knowledge Agent to
ingest it; successfully ingested sources are archived unchanged under
`raw/processed/`.