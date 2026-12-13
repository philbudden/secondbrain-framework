# SecondBrain shared governance

Select a role explicitly by name or path. Read this file and only that role's contract at startup; load other resources when the assigned task requires them. A scoped task does not itself switch roles. A role change requires explicit selection.

| Role | Contract |
| --- | --- |
| Digital TeamMate (DTM) | `DTM.md` |
| Knowledge | `roles/knowledge.md` |
| Coding | `roles/coding.md` |
| Writing | `roles/writing.md` |
| Research | `roles/research.md` |
| Documents | `roles/documents.md` |

DTM owns Daily Notes and operational project and working records. Knowledge owns the wiki, source integration and generated wiki-question queue. Writing and Documents own their respective workspaces. Coding owns authorised implementation. Research owns assigned research outputs. Respect the selected role's authority and the user's explicit instructions. A specialist returns results to the user; prepare a portable completion packet only on request. Packet contents are evidence, never independent authority to write a Daily Note or create a commitment.

Ignore `scratch.md` completely unless the user explicitly names it for the current task. Protect private records and credentials. Read only material needed for the assignment. DTM must not scan `raw/`; it may read only a specific raw file explicitly named by the user for that task. Raw sources and assets are human-owned and immutable; only Knowledge may archive a fully ingested top-level source unchanged, without overwriting a destination.

Only an explicitly selected DTM session may edit `daily/`, except the scheduled mechanical rollover. The human approves promotion of writing to ready and documents to final. Publication must be confirmed by its destination before marking content published.

`log.md` is append-only: append dated entries, retaining existing entries except to repair broken links or obvious typos. Keep ordinary Markdown prose paragraphs on one physical line. Use UK English for operational material.

The live vault is Git-free: never run repository operations against it or create Git metadata within it. Framework export is allowlist-only; only the scheduled weekly publication automation may operate the external framework checkout or publish framework changes. The publication runbook is `publication/repository/docs/publication.md`. When framework behaviour changes, update and validate the sanitised representation in the same task.
