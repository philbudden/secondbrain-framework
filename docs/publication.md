# Publication and versioning

## Safety properties

- The live vault is never a Git repository.
- Export starts from an explicit manifest, not an ignore file.
- Personal content paths are denied even if accidentally allowlisted.
- Staged text is scanned for home paths, email addresses, and live-vault
  identifiers before touching the public checkout.
- The target must be a separate Git checkout outside iCloud.
- A no-change export creates no branch, commit, or pull request.

## Weekly flow

The scheduled definition invokes `tools/publish_framework.py` directly without an agent or inference. Configure its placeholders and a separate, clean public checkout. With `--ssh-host`, the live vault host exports, privacy-scans and validates a temporary framework tree, then streams only that tree over SSH to a temporary directory on the checkout host. The receiver checks the export fingerprint and runs the same publisher and validation there. Without `--ssh-host`, the checkout is local. Configure host-specific values outside the public framework. The script defaults to the `main` base branch; supply `--base` in the scheduled command if the repository uses another branch. Release notes must already be present in the canonical `publication/repository/CHANGELOG.md`; the publisher checks history but does not write them.

The publisher builds and validates a sanitized staging tree, fetches and fast-forwards the selected base branch,
and compares its content fingerprint. When a
meaningful diff exists it creates a fingerprinted weekly branch, validates the
export, commits, pushes, and opens an assigned draft pull request. Re-running
the same export reuses the branch or existing pull request. If an earlier
framework publication PR is still open, the run defers rather than creating a
stack of noisy or competing reviews.

Interactive agent sessions never publish directly. They may update and validate
the live canonical framework, but must leave the external Git checkout and
GitHub untouched. The scheduled weekly automation is the sole authorised
promotion path.

## Review and promotion

Review the generated PR with special attention to the privacy boundary,
contracts, automation behaviour, and install output. Merge only intentional
changes. Release tags should use semantic versioning and summarize migration
requirements in the changelog.

Keep `CHANGELOG.md` grouped by the date the framework change was made. The
`[Unreleased]` section is only a holding heading; `Added`, `Changed`, and other
Keep a Changelog subsections must appear under a dated `## [YYYY-MM-DD]`
section, never directly under `[Unreleased]`. Dated release notes are
append-only: retain every existing dated item verbatim, adding new items to its
own date or the applicable existing date rather than replacing an earlier
week's item. The publisher validates this against the current default branch
before it creates a publication commit.

## Rollback

Do not use Git directly in a live synchronized vault. Instead:

1. identify the last known-good tag or commit in the public repository;
2. check it out in the separate repository clone;
3. preview restoration with `python3 install.py --vault /path --dry-run`;
4. restore only reviewed framework files, using `--force` deliberately;
5. validate the live system and record the rollback in its system log.

Personal knowledge remains outside this version history and is unaffected.
