# Changelog

This project follows Keep a Changelog principles and uses semantic versioning
for tagged releases.

## [2026-12-24]

### Added

- Publication manifest entries may carry an optional `override` object: the exporter writes the declared neutral content to the entry destination instead of copying the live file. Override entries must name a file source, and the staged tree still passes the full privacy scan. The mechanism lets an allowlisted configuration file ship convention-level seed defaults while the live vault keeps its full personal state.
- The installation guide records that no `raw/` or `daily/` seed files ship by design: the component validator forbids installer ownership of content under those roots, Core creates those directories empty, and users create Daily Notes through the DTM and raw sources through the Knowledge workflow.
- New-vault onboarding: Core now ships a neutral root `README.md` seed describing what SecondBrain is, explicit role selection, start-here navigation, an example prompt for onboarding an agent harness — integrating the framework and scheduling the Daily Note rollover from the installed automation definition — and the guarded DTM and Knowledge workflows. Capability-neutral and user-agnostic; like all seeds it never overwrites an existing file.

### Changed

- The shipped Obsidian `app.json` seed now uses the override mechanism and carries only the SecondBrain folder conventions (`promptDelete`, `alwaysUpdateLinks`, `newFileLocation`, `newFileFolderPath`, `attachmentFolderPath`). Personal editor choices (`vimMode`, `openBehavior`) no longer leave the vault; the live `.obsidian/app.json` is untouched.
- The seed defaults exported from the empty-vault example tree now carry user-facing wording: the example-specific residue (the "This public example contains no …" pattern and sanitised-seed phrasing) is replaced with neutral descriptions of each workspace's purpose, and the structural setup log entries keep their parseable format and 1970-01-01 dates. Wording only; installation behaviour is unchanged.

## [2026-12-20]

### Added

- The Documents component manifest declares its third-party DOCX-export dependency as a `python-module` prerequisite: the importable module `docx`, provided by the `python-docx` package named in the installation guide. Prerequisites are declarative metadata; the installer does not probe them on the host.

### Changed

- The DTM contract now establishes delegation-preparation boundaries: preparing a task for delegation must not extend into performing it. DTM gathers only the context necessary to state a brief's objective, context, constraints, permissions and expected outcomes, references existing evidence by location instead of independently investigating or processing it, and leaves detailed investigation, diagnosis, research, solution design and implementation to the selected specialist across all roles. Permissions granted to a specialist for a task do not implicitly extend to DTM, and the boundary turns on the purpose of an activity rather than particular tools, preserving DTM's own legitimate information gathering. A matching behaviour-inventory entry records the boundary.
- The CI validation workflow installs its test dependencies from a pinned `requirements.txt` (`python-docx==1.2.0`, the version the 20 December green run validated) rather than an unpinned `pip install`, so the regression suite's dependency version is deterministic.
- `actions/checkout` and `actions/setup-python` are bumped to their current stable major (v7), moving the workflow off the deprecated Node.js 20 action runtime; the workflow's usage surface — `pull_request`/`push` triggers, default checkout inputs and `python-version: "3.11"` — is unaffected by the intervening majors' breaking changes.

### Fixed

- The CI validation workflow now installs the third-party `python-docx` package before running the regression suite, so the DOCX export regression coverage runs in CI instead of failing on a missing module import. Installation guidance now records `python-docx` as a dependency of the Documents module's DOCX export.
- The CI "Install and lint sanitized example" step now validates the component-driven installation model: it checks the installed-state record and the Core skill, then runs the components, wiki and DTM lints against the clean installed vault, matching the publisher's own export validation. It replaces assertions for resources the 18 December installer redesign deliberately no longer installs for ordinary users — the behaviour inventory, the combined voice skill, and module tools such as `documents.py` and `writing.py`; module lints remain covered by the full-install regression test.

## [2026-12-18]

### Added

- Component-driven installation: five component manifests (`contracts/components/`) declare Core plus the optional Coding, Research, Writing and Documents modules, each requiring only Core. `install.py` resolves selections and dependencies, installs files, workspace directories and seed files, records the installed set and every managed resource with source revisions and SHA-256 hashes in `contracts/installed-state.json`, renders the generated `start-here.md` capabilities region from installed navigation contributions, and composes `.opencode/opencode.json` additively so agents exist only for installed roles. Installation never activates automations, changes agent selection, configures inference or grants permissions.
- Neutral Core-owned shared anti-AI rules at `voice/anti-ai-style-rules.md`, referenced by both voice modes through user-configurable shared configuration.
- Sanitised workspace seed defaults under `framework/defaults/`, exported from the empty-vault example tree; the Documents README seed no longer comes from the live vault.
- `tools/components.py` lint now validates the real component manifest bundle alongside the synthetic example profiles.

### Changed

- Split the combined voice skill into `skills/blog-voice/` (Writing) and `skills/document-voice/` (Documents). Each mode reads only its own approved corpus — `writing/ready/` and `writing/published/`, or `documents/final/` — and neither module depends on the other.
- `AGENTS.md` is now capability-neutral: it lists the Core roles and treats the installed `roles/` directory as the authoritative specialist list, so a Core-only installation carries no dangling references.
- `templates/voice-pack.md` is Core-owned and neutralised for both voice modes.
- The installer no longer copies the whole framework subtree: distribution and development infrastructure (`tests/`, exporter/publisher tools, behavioural fixtures, the behaviour inventory and the publication automation) stays in the public repository and is not installed for ordinary users.
- Publication validation runs the behavioural and component contract lint against the staged tree and the Core, wiki and DTM lints against a clean installed vault.

### Removed

- The combined `skills/voice/` skill and the live `documents/README.md`-derived seed mapping.

## [2026-12-16]

### Added

- Daily Note lint now detects stale Focus references: a numbered Focus item whose wording matches no top-level task in the same note is reported as an error naming the note and item, because Focus references top-level tasks by exact wording and a dangling item would silently corrupt the achieved-versus-focus day comparison. Completed tasks still satisfy the match, placeholder and intentionally empty morning Focus states are ignored, and the check applies from the date exact-wording Focus became the live practice, exempting earlier shorthand or prose Focus notes.
- Daily Notes now support guarded task rewording: an `update-task` change and CLI command correct the wording of one exact task by wording path under the same ambiguity and confirmation guards as completion and removal, keeping its identity, placement and hierarchy; a reword is rejected while the day's Focus references the wording or for recurring instances whose wording belongs to `dtm/recurring-tasks.json`, and the audit trail is the activity entry recorded with the write carrying the old and new wording.
- Daily Notes now support guarded activity-entry correction: a `fix-activity` change and CLI command repair an obvious typo or broken link in one unambiguously matched activity entry, preserving its timestamp and actor, with an explicit correction acknowledgement required and no route for rewriting history or deleting entries.
- Daily Notes now support guarded task removal: a `remove` command and an `apply` `remove-task` operation delete one exact task by wording path under the same ambiguity and confirmation guards as completion. Removal cleanly deletes the task and its descendants, never completes an ancestor, and keeps its audit trail in the activity entry recorded with the write rather than in the note; removing an instance does not disable its recurrence rule.
- Wiki lint now deterministically detects references to other filesystems (machine-local paths, network mounts, ephemeral hosts) with error and warning tiers, and downgrades declared external origins — `source_archived: external` with a Provenance-limitation section — to documented standing-limitation warnings.
- Shared governance now requires content links and provenance references to target vault artefacts only, with locations on other filesystems never presented as resolvable pointers or permanent homes; a companion Knowledge clause governs genuinely unarchivable sources.

### Changed

- Guarded Daily Note commands now refuse silent task preselection: `complete` lists every candidate and writes nothing until the user has identified the intended task and an explicit confirmation token is supplied, and `apply` completions with duplicate wording must enumerate the alternatives considered.
- Removed the obsolete AMD64/Rosetta container architecture preference from the Coding role contract; container architecture now follows the local environment guidance and the target project's constraints.

### Fixed

- Daily Note rollover now carries unresolved blockers into the next Daily Note, preserving their wording and respecting intentional removals.

## [2026-12-15]

### Fixed

- Resolve usable browsers for Mermaid and Marp, and fix Typst font selection and Mermaid sizing and paths in PDF exports.

## [2026-12-14]

### Added

- Native OpenCode primary agents for the six existing contracts, portable skill discovery and Daily Note edit safeguards.
- A harness-agnostic onboarding process and reusable prompt for integrating the existing framework with native agent capabilities.

### Changed

- Define weekly framework publication as a direct deterministic command rather than an agent prompt.
- Support publishing a locally validated sanitised export to a separate checkout host over SSH.
- Allow Coding to load private environment guidance on demand and recognise host-only development operations without prescribing a particular infrastructure.

## [2026-12-12]

### Changed

- Introduced six portable role contracts, scoped DTM operations, user-carried completion packets and direct mechanical rollover.

### Fixed

- Export an empty recurrence seed, avoid false privacy-scan matches on generic service-account names, and keep blog voice checks scoped to the blog corpus.
- Correct specialist ownership, expose morning readiness and handoff preflight, and repair recurrence carry-forward, task ancestry and exact reference matching.
- Preserve an existing or intentionally empty Focus when preparing a pending morning recap, and generate patch examples only for unfinished preparation.

### Added

- Add guarded task completion and morning preparation commands, bounded whole-entry recaps, and synthetic adoption scenarios.

### Fixed

- Explain malformed or miswrapped patches and invalid Focus fields without writing, and clarify stale and ambiguous task recovery.

### Added

- A bounded, read-only local DTM experiment role for answering questions from explicitly supplied copies of operational notes.
- An experimental Codex CLI adapter for trialling that shared role with a local model and selected note copies.

## [2026-12-08]

### Fixed

- DTM hand-offs can use the Codex queue on the target host when a cross-chat send tool is unavailable, with delivery verification and a copyable manual fallback.

## [2026-12-07]

### Fixed

- DTM lint recognises explicitly dated retrospective activity records, allowing missing historical log references to be repaired without reordering the append-only log. A `<!-- dtm-backfill: YYYY-MM-DD -->` marker identifies the original activity date in a DTM log entry.

## [2026-12-02]

### Changed

- DTM task guidance retains outstanding user-assigned project outcomes across rollover, including later-phase and dependency-blocked work, while Focus remains the day’s actionable priorities.

## [2026-11-25]

### Fixed

- Document lint now recognises indexed Markdown deliverables using the same extension-normalisation rule as other Markdown document links.

## [2026-11-11]

### Changed

- DTM contracts, the Daily Note template, and rollover guidance now require Focus items to come from top-level tasks, keeping subtasks out of Focus.
- DTM task guidance now treats user status updates as context by default and prohibits creating tasks from them without clear user authority or an existing assigned outcome.
- DTM task guidance now preserves existing task wording and hierarchy during status updates; progress belongs in Notes & Activity, and subtasks require explicit user direction.

## [2026-10-29]

### Changed

- DTM task handling now requires immediate recursive parent completion checks after checking off a child, plus a final stale-parent review before closing out Daily Note edits.

## [2026-10-23]

### Fixed

- Daily rollover now preserves incomplete nested task hierarchies while omitting completed tasks.

## [2026-10-21]

### Changed

- DTM task guidance now requires explicit user adoption, an existing user-assigned outcome, or necessity to complete an assigned outcome before creating a follow-up task.
- DTM task guidance now closes a parent task when all its child tasks are checked off.
- DTM guidance now prevents unadopted hand-off open points from being treated as outstanding user commitments.

## [2026-10-19]

### Added

- A PDF-to-Markdown skill for faithful, human-readable conversion from a freshly supplied source URL.
- A Stage 0–2 modularisation baseline, checked component ownership inventory, versioned manifest and installed-state contracts, deterministic validator, and synthetic profile and failure fixtures. Installation and publication behaviour remain unchanged.
- Stage 2 source mappings in installed state and a scoped harness inventory contract with declared permission claims and validation fixtures.

### Changed

- Non-DTM work is handed to the DTM only when the human explicitly invokes `dtm-handoff`; agents must not initiate hand-offs or treat incoming payloads alone as Daily Note authority.
- DTM task guidance now keeps incidental opportunities to polish, check, reformat, or extend work as context unless they are necessary to complete the agreed outcome.

### Fixed

- The task-envelope regression test now locates the tool in both the source-vault and published-framework layouts.
- Documents lint now recognises Markdown reference files listed by their Obsidian links in the curated index.

## [2026-10-11]

### Changed

- DTM task guidance treats normal sharing, sending, handover, and publication as part of completing work unless a separate follow-up is requested.

## [2026-09-29]

### Added

- Provider-neutral `no-llm`, `routine`, `balanced`, and `strong` task profiles, plus versioned task and completion envelopes with dependency-free packet validation. The contracts retain the existing DTM hand-off and Daily Note authority boundary without selecting models or dispatching workers.

### Changed

- Daily Note guidance now classifies tasks by whether they are work for the user's employer, while treating extracurricular work as personal and using contextual judgement for ambiguous cases.

## [2026-09-21]

### Added

- An eleven-case behavioural migration suite, fixture-run evaluator CLI, and model-comparison runbook covering core ingestion, query, opinion, DTM, lifecycle, privacy, and automation boundaries.

## [2026-09-20]

### Added

- Three synthetic behavioural fixtures for non-DTM Daily Note write authority, voice-draft exclusion, and raw-archive filename collisions, with a harness-neutral evaluator for observable filesystem and trace outcomes.

### Changed

- DTM recurring-task guidance and defaults now distinguish remaining user actions from automated events, preserve intentional task removals, and avoid professional commitments on explicitly non-working days.
- Framework validation now runs on pushes to `main`, while export handling excludes generated Python bytecode and permits only synthetic fixture Daily Notes in the published test suite.

## [2026-09-15]

### Added

- Publish workspace-index generation and lint tooling, with regression coverage for project and work indexes.

## [2026-09-08]

### Added

- A versioned behaviour-contract inventory and dependency-free validator covering role boundaries, source and content lifecycles, privacy, automation, storage, and harness assumptions.

### Changed

- Framework installation, export validation, CI, and regression tests now include the behaviour-contract inventory so contract drift is detected before release.
- DTM coordination now uses a discoverable `DTM YYYY-MM-DD` session title and explicitly reserves Daily Note writes for activated DTM threads; non-DTM work is handed back for DTM interpretation and capture.
- Installation, architecture, and operations guidance now document the contract checks, DTM hand-off path, and support for non-iCloud vault storage providers.

## [2026-08-31]

### Added

- `dtm-handoff` skill for sending incremental work-thread outcomes to the active DTM thread without granting Daily Note write authority.

### Changed

- Daily Note writes are now reserved for explicitly DTM-activated threads, with scheduled rollover as the only direct-write exception.

## [2026-08-24]

### Changed

- Writing archive rules now support unpublished superseded drafts retained as source material, while still preserving former publication metadata for archived published pieces.

## [2026-08-17]

### Added

- Core guidance now recognises a practical review tools index for reusable tests, heuristics, taxonomies, checklists, and decision lenses created in the wiki.

### Changed

- Writing and newsletter templates now include an italic generative-AI-use preface at the end of new publishable bodies.
- Voice analysis now weights more recent approved writing more strongly, so older accepted prose does not permanently anchor the user's developing style.

## [2026-08-03]

### Changed

- Daily Note rollover now replaces earlier previous-note pointers cleanly, keeping a single current link to the preceding note.

## [2026-07-30]

### Added

- Separate voice-pack profiles for public writing and internal documents, with shared protected anti-AI style rules and a rollback copy for each generated profile.

## [2026-07-28]

### Added

- Marp slide-deck support, with a canonical Markdown deck template, a SecondBrain theme, deck-aware validation, and managed PDF, PowerPoint, and speaker-note exports.

### Changed

- Document and slide-deck workflows now keep Markdown as the canonical source throughout drafting, approval, and delivery; exported files remain generated deliverables.

## [2026-07-27]

### Added

- `resolve-document-items` skill for closing open questions, unowned actions, assumptions, and pending decisions in documents through a calm one-question-at-a-time workflow.
- DOCX deliverable generation now renders Markdown pipe tables as Word tables.

### Changed

- DOCX generation now supports standard Markdown image links and preserves a more natural document structure in exported Word files.
- Daily Notes are retained together in the main workspace, and DTM validation checks that referenced projects, working notes, documents, and writing items have a same-day activity-log record.
- Framework validation now detects out-of-order system-log entries.

## [2026-07-19]

### Added

- `thinking-interview` skill for working through a question with structured prompts before committing to a conclusion.
- Lifecycle validation for archived writing, including the former publication URL, publication date, archive date, and archive reason.

### Changed

- Daily Note and working-note workflows were refined around stable focus commitments, durable working-note status, and clearer operational continuity.

## [2026-07-12]

### Added

- Markdown-to-PDF skill and managed Markdown-to-DOCX deliverable generation.
- Working-note template and workspace conventions for retained operational research, plans, and decision support.

### Changed

- Daily Note rollover and framework export checks were strengthened to preserve continuity and public-safe framework output.

## [2026-07-06]

### Added

- Managed `writing/` and `documents/` workspaces, including draft, ready, final, published, and deliverable lifecycle rules.
- DTM and voice skills, writing and document lint tools, reusable writing/document templates, and scheduled drafting and publishing automation definitions.
- Thread-scoped DTM sessions and a durable queue for wiki open questions.

### Changed

- The publication boundary now excludes personal writing and documents as well as Daily Notes, wiki content, and other live-vault material.

## [2026-06-23]

### Added

- Initial Knowledge Agent and Digital TeamMate framework.
- Allowlist-only publication boundary, repeatable installer, sanitized automation definitions, and empty-vault example.
