# Installation

Run `python3 install.py --vault /path/to/vault` from an extracted framework distribution. Existing files are preserved unless `--force` is explicitly supplied. Use `--dry-run` to preview. The installer copies shared governance, role contracts, tools, schemas, templates and portable procedures; it does not activate a scheduler or configure inference.

Open the vault in a harness with filesystem and command access. If it does not discover `AGENTS.md`, explicitly request it. Select one role by name or contract path; that role's contract describes startup and on-demand resources. Choose and configure your own harness, model and inference backend outside the vault. A harness shortcut, if desired, belongs in that harness's local configuration.

Automation definitions are templates; configure the required local scheduling separately. The DTM daily rollover executes `python3 tools/dtm.py rollover` at 00:01 in the user's local time. The first DTM session prepares the semantic morning summary.
