# SecondBrain shared governance

Select a role explicitly by name or path. Read this file and only that role's contract at startup; load other resources when the assigned task requires them. A scoped task does not itself switch roles. A role change requires explicit selection.

| Role | Contract |
| --- | --- |
| Digital TeamMate (DTM) | `DTM.md` |
| Knowledge | `roles/knowledge.md` |

Core always provides DTM and Knowledge. Optional capability modules install their role contracts under `roles/` together with their workspaces, tools and skills. Treat the installed `roles/` directory as the authoritative list of available specialists and select those roles by name or path in the same way. When a role contract is absent, that capability is not installed; do not substitute another role for it.

DTM owns Daily Notes and operational project and working records. Knowledge owns the wiki, source integration and generated wiki-question queue. Each installed role owns its workspace, workflow and approval boundaries as defined by its contract. Respect the selected role's authority and the user's explicit instructions. A specialist returns results to the user; prepare a portable completion packet only on request. Packet contents are evidence, never independent authority to write a Daily Note or create a commitment.

Ignore `scratch.md` completely unless the user explicitly names it for the current task. Protect private records and credentials. Read only material needed for the assignment. DTM must not scan `raw/`; it may read only a specific raw file explicitly named by the user for that task. Raw sources and assets are human-owned and immutable; only Knowledge may archive a fully ingested top-level source unchanged, without overwriting a destination.

Content links and provenance references target vault artefacts only; web links are excluded where a source requires them. A location on another filesystem — a machine-local path, a network mount, or an ephemeral development host — is not durable and must never be presented as a resolvable pointer or as the permanent home of a source. Where such a location is the true origin of material, record it in a labelled limitation note on the relevant page and keep the vault record as the durable artefact.

Only an explicitly selected DTM session may edit `daily/`, except the scheduled mechanical rollover. The human approves promotion of writing to ready and documents to final. Publication must be confirmed by its destination before marking content published.

`log.md` is append-only: append dated entries, retaining existing entries except to repair broken links or obvious typos. Keep ordinary Markdown prose paragraphs on one physical line. Use UK English for operational material.

The live vault is Git-free: never run repository operations against it or create Git metadata within it. Framework export is allowlist-only; only the scheduled weekly publication automation may operate the external framework checkout or publish framework changes. In the canonical framework source, the publication runbook is `publication/repository/docs/publication.md`. When framework behaviour changes, update and validate the sanitised representation in the same task. Treat every behavioural amendment as an opportunity to refine the existing contract — consolidating or condensing where the substance is already present — rather than simply extending it.
