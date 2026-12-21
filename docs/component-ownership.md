# Component ownership and integration map

This map describes how distributed resources are owned and how ownership became the basis of selective installation. `framework/contracts/resource-ownership.json` is the machine-checkable inventory: each `publication/manifest.json` source has a rule, and more specific overrides classify mixed directories. The allowlist supplies the exact source-to-public-path mapping. A directory rule applies to every contained file, including new files, until an explicit override changes it. `python3 tools/contracts.py lint` expands the rules and verifies coverage of all allowlisted files.

The inventory now backs the real component manifests in `framework/contracts/components/`: Core plus the optional Coding, Research, Writing and Documents modules. `python3 tools/components.py lint` validates both the synthetic example profiles and the real manifest bundle, and the manifest sources must match the inventoried export sources exactly.

## Boundaries

| Owner | Distributed sources and installed destinations | Lifecycle and dependency notes |
|---|---|---|
| Core | `AGENTS.md`, `DTM.md`, `roles/knowledge.md`, `contracts/` (schemas, examples, the five component manifests and the shared anti-AI rules mapping), `tools/{dtm,workspaces,wiki,task_envelopes,components}.py`, generic templates, base skills, Core automation definitions, `voice/anti-ai-style-rules.md`, and the three allowlisted `.obsidian` defaults. The public exporter maps these under `framework/`; the installer maps them to vault-root equivalents. | Code, contracts and instructions are framework-managed. `.obsidian` settings, workspace README seeds and the recurring-task configuration are seed-once/user-editable. Knowledge, Daily Notes, `projects/` and `work/` are user-owned data, even though Core owns their generic tools and workflows. Core-only installation is a coherent, fully functioning SecondBrain. |
| Writing | `roles/writing.md`, `tools/writing.py`, the writing template, `skills/blog-voice/`, the Writing automation definitions and the Writing empty-vault seeds. | Editorial lifecycle and blog voice belong here. The blog voice corpus is `writing/ready/` and `writing/published/` only. `writing/index.md` is curated after seeding; articles and voice evidence are user-owned. Requires only Core. |
| Documents | `roles/documents.md`, `tools/{documents,document_deliverables,decks}.py`, `tools/marp-chrome`, document and deck templates and theme, `skills/{document-voice,markdown-to-pdf,resolve-document-items}/`, and Documents empty-vault seeds. | Canonical Markdown, document index, deliverables and document voice belong here. The document voice corpus is `documents/final/` only. `documents/index.md` is curated after seeding; canonical content remains user-owned. PDF/DOCX/Marp/browser prerequisites are Documents-specific rather than Core imports. Requires only Core. |
| Coding and Research | `roles/coding.md` and `roles/research.md` plus their OpenCode agent profiles. | Capability contracts and harness profiles only; no workspace of their own. Each requires only Core. |
| Distribution/development | `publication/repository/` outside the empty-vault seeds, `tests/`, `publication/manifest.json`, the exporter/publisher, `tools/contracts.py`, `tools/behavioural_fixtures.py`, `contracts/behaviour-inventory.json` and the framework publication automation definition. | These are public repository or publication infrastructure. They are exported for development but are not installed into ordinary user vaults. Public export remains independently allowlisted. |

The shared anti-AI rules live at the neutral Core-owned path `voice/anti-ai-style-rules.md` and are referenced by both voice modes without either module depending on the other. `templates/voice-pack.md` is Core-owned and neutralised for both modes. The former combined `skills/voice/` is split into `skills/blog-voice/` (Writing) and `skills/document-voice/` (Documents); there is no separate Voice module.

## Resolved former dependencies

The Stage 1 map flagged these cross-capability dependencies for removal; all are resolved:

- `AGENTS.md` is capability-neutral: it lists only the Core roles and treats the installed `roles/` directory as the authoritative specialist list. `DTM.md` contains no Writing or Documents workflow sections.
- Blog voice analysis reads only `writing/ready/` and `writing/published/`; document voice analysis reads only `documents/final/`. Neither skill reads the other workspace, and `tools/writing.py` voice validation no longer counts `documents/final/`.
- `templates/voice-pack.md` refers only to the neutral `voice/anti-ai-style-rules.md`.
- The distributed `framework/defaults/documents/README.md` seed comes from the sanitised example tree, not the live README, so no Writing voice references reach a Documents-only installation.

## Shared integration points and authority

| Point | Rule |
|---|---|
| `start-here.md` | Core owns one `<!-- secondbrain:capabilities:start -->` / `end` region rendered from installed components' navigation contributions. Components contribute validated entries only. Text outside the region is preserved byte for byte; a page without markers is never modified. The live personalised page keeps its authored form until its owner inserts the markers. |
| Workspace indexes | `work/index.md` and `projects/index.md` are curated by Core's `workspaces.py`; `writing/index.md` and `documents/index.md` are curated by their domain tools. Seed-once/user-owned indexes: installation never regenerates or overwrites their edited contents. |
| Instruction/skill discovery | Manifests declare instruction, skill, validator and automation paths. `AGENTS.md` and the installed `roles/` directory drive runtime discovery; harness adapters (such as the OpenCode composition) apply only installed entries. An absent module leaves no dangling instruction, profile, reference or validation requirement. |
| Configuration and automation | `.obsidian` defaults are seed-once public configuration. Automation definitions are templates, separate from scheduler activation: installing a definition never activates an automation, changes agent selection, configures inference or grants permissions. |
| Validation | `tools/components.py` validates manifests, installed state, the harness inventory and navigation regions, and checks the ownership inventory against the export allowlist. Workspace and domain tools lint their own content. An installed vault runs the Core validator plus each installed module's declared lints. |

`component-examples.json` and `tests/fixtures/components/negative-cases.json` remain synthetic example profiles and failure cases for the contracts; `contracts/components/*.json` are the active manifests. No private extension source is present in the public allowlist; a private component uses the same manifest shape but requires separately controlled source and publication authority.