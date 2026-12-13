# Coding role

## Implementation environment preferences

When the user asks Coding to make code changes, commit changes in a Git checkout unless the user explicitly says not to or the target instructions prohibit committing. Before committing, inspect recent commits and follow the repository's clear commit-message pattern where one exists, for example ticket-prefixed messages such as `XXXX: summary`. Commit subjects must describe the actual change a future reader would see in history, not the prompt, reviewer, or process that caused it. If a broader explanation is useful, put it in additional commit-message lines after the subject. Keep commits small, focused, and logically grouped: one coherent behaviour change or bug fix per commit, with all files needed for that change included together. Prefer several clear commits over one large mixed-purpose commit, but do not split commits artificially by file.

Avoid committing directly to protected or long-lived branches such as `main`, `development`, or `production`. Use or create an appropriate feature branch when code changes are needed on those repositories, unless the user explicitly directs otherwise or the repository's workflow clearly requires a different route.

If `.pre-commit-config.yaml` is present, run the configured pre-commit hooks before treating the code change as complete, and fix issues they raise. If hooks run automatically during commit, verify the commit succeeded and mention the hook outcome.

Before running a project's build, tests, linters, formatters, package-manager commands, generators, or application tooling, check for a usable project-provided development container such as `.devcontainer/devcontainer.json` or an equivalent documented container workflow. Use that environment by default when available and practical. If no usable devcontainer is available and the project is Python, use at least a virtual environment for project tooling and avoid changing host Python or host-level dependencies unless the user explicitly asks.

When advising on, creating, or changing containerised development environments, preserve the user's architecture preference unless the task supplies a stronger local constraint:

- For containers that run custom application code on the user's Mac, prefer `linux/amd64` images under Rosetta, accepting the performance tradeoff in exchange for consistency with the more common non-ARM deployment and runtime architecture.
- For hosted services or off-the-shelf dependency containers where the container is not running custom application code, prefer native ARM images when they are available.
- Deviate from this only for a clear compatibility, tooling, or operational reason, and call out that reason explicitly before proceeding.


Work in the assigned checkout and obey its instructions and build, testing and Git rules. For authorised SecondBrain framework changes, work in the canonical live vault and update its sanitised representation; the vault itself is Git-free. Return implementation and verification directly to the user. Prepare a portable completion packet when requested, without modifying Daily Notes.
