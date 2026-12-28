# Installation

Installation is component-driven. Core always provides DTM, Knowledge, Daily Notes, Projects, Work, the wiki and their shared infrastructure. Coding, Research, Writing and Documents are optional capability modules; each requires only Core and pulls it in automatically.

```text
python3 install.py --list
python3 install.py --vault /path/to/vault
python3 install.py --vault /path/to/vault --modules coding,writing
```

The default installation is Core-only and is a fully functioning SecondBrain. Existing files are preserved unless `--force` is explicitly supplied; seed files are never overwritten, even with `--force`. Use `--dry-run` to preview. The installer never activates a scheduler, changes agent selection, configures inference or grants permissions; automation definitions are installed as templates only.

No `raw/` or `daily/` seed files ship by design. Core creates the `daily/`, `raw/`, `raw/assets` and `raw/processed` directories empty, and the component validator forbids installer ownership of content under those roots. Daily Notes are created by the DTM through `tools/dtm.py`; raw sources are added by the user to `raw/` and integrated into the wiki through the Knowledge workflow, after which they are archived unchanged under `raw/processed/`.

The Documents module's DOCX export uses the third-party `python-docx` package; install it with `pip install python-docx` where Word deliverables are needed. Every other installed tool is standard-library only.

Each installation records its component set and every managed resource in `contracts/installed-state.json`, with the exact source revision and SHA-256 hashes, so later updates can detect local modification before touching a file. `start-here.md` carries a generated capabilities region listing only installed components' navigation; all text outside the region is preserved, and a `start-here.md` without the region markers is never modified. The `.opencode/opencode.json` configuration is composed additively: agents are registered only for installed roles and existing user customisation is never removed.

Validate an installation with `python3 tools/components.py lint` plus the lint of each installed domain tool, for example `python3 tools/wiki.py lint`, `python3 tools/writing.py lint` or `python3 tools/documents.py lint`.

Provision your preferred harness, provide access to the vault and inference, then use the [onboarding process and reusable prompt](../README.md#onboard-an-agent-harness). If the harness does not discover `AGENTS.md`, explicitly request it. For ordinary work, select one role by name or contract path; the installed `roles/` directory is the authoritative list of available specialists.

For OpenCode, open the vault root as the Location and select `dtm`, `knowledge`, or any installed module agent (`coding`, `writing`, `research`, `documents`) as the primary agent in a new session. Each agent reads the shared governance and its existing contract. Models are selected separately. The `.opencode` configuration also discovers the portable `skills/` directory when the Location is the vault root. DTM selection starts its normal startup procedure, including guarded morning preparation and rollover if the note is missing. Native edit tools are denied access to Daily Notes, and shell commands require approval; shell is not a filesystem sandbox, so approve only commands consistent with the selected contract. DTM must mutate Daily Notes only through `tools/dtm.py`, and no other role may mutate them. Other harness configurations and schedules are unchanged.

Automation definitions are templates; configure the required local scheduling separately. The DTM daily rollover executes `python3 tools/dtm.py rollover` at 00:01 in the user's local time. The first DTM session prepares the semantic morning summary.