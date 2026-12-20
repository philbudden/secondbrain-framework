#!/usr/bin/env python3
"""Publish a sanitized framework branch and assigned draft pull request."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from export_framework import ExportError, export_framework, staged_files, tree_digest

LIVE_ROOT = Path(__file__).resolve().parent.parent


class PublishError(RuntimeError):
    pass


def run(command: list[str], check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, text=True, capture_output=True, env=env)
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise PublishError(f"Command failed ({' '.join(command[:3])}): {detail}")
    return result


def git(target: Path, *arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run(["git", "-C", str(target), *arguments], check=check)


def assert_target(target: Path) -> None:
    target_text = str(target)
    if target == LIVE_ROOT or LIVE_ROOT in target.parents or target in LIVE_ROOT.parents:
        raise PublishError("Public checkout must be separate from the live vault")
    if "Mobile Documents" in target.parts or "iCloud~md~obsidian" in target_text:
        raise PublishError("Public checkout must not be inside an iCloud-synchronized path")
    if (LIVE_ROOT / ".git").exists():
        raise PublishError("Live vault contains forbidden .git metadata")
    if not (target / ".git").exists():
        raise PublishError(f"Target is not a Git checkout: {target}")
    top = Path(git(target, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if top != target:
        raise PublishError(f"Target is not the repository root: {target}")


def repository_digest(target: Path) -> str:
    with tempfile.TemporaryDirectory(prefix="secondbrain-current-") as temporary:
        snapshot = Path(temporary)
        for source in staged_files(target):
            relative = source.relative_to(target)
            if ".git" in relative.parts or source.name in {".DS_Store"} or "__pycache__" in relative.parts:
                continue
            destination = snapshot / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return tree_digest(snapshot)


def replace_worktree(target: Path, staging: Path) -> None:
    for child in target.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    for source in staged_files(staging):
        destination = target / source.relative_to(staging)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def validate_export(target: Path) -> None:
    python_files = [str(target / "install.py")]
    python_files.extend(str(path) for path in sorted((target / "framework" / "tools").glob("*.py")))
    env = os.environ.copy()
    # Never leave bytecode caches behind: they would alter the staged tree digest.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory(prefix="secondbrain-install-") as temporary:
        env["PYTHONPYCACHEPREFIX"] = str(Path(temporary) / "pycache")
        run([sys.executable, "-m", "py_compile", *python_files], env=env)
        run([sys.executable, str(target / "framework" / "tools" / "contracts.py"), "lint"], env=env)
        vault = Path(temporary) / "vault"
        run([sys.executable, str(target / "install.py"), "--vault", str(vault)], env=env)
        run([sys.executable, str(vault / "tools" / "components.py"), "lint"], env=env)
        run([sys.executable, str(vault / "tools" / "wiki.py"), "lint"], env=env)
        run([sys.executable, str(vault / "tools" / "dtm.py"), "lint"], env=env)


def dated_changelog_items(path: Path) -> dict[str, list[str]]:
    """Return list items grouped by dated release heading in a changelog."""
    dated_heading = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\]$")
    items: dict[str, list[str]] = {}
    current_date: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = dated_heading.match(line)
        if match:
            current_date = match.group(1)
            items.setdefault(current_date, [])
        elif line.startswith("## "):
            current_date = None
        elif current_date and line.startswith("- "):
            items[current_date].append(line)
    return items


def validate_changelog_history(target: Path, staging: Path) -> None:
    """Reject an export that would remove an already published dated item."""
    published = dated_changelog_items(target / "CHANGELOG.md")
    proposed = dated_changelog_items(staging / "CHANGELOG.md")
    removed = [
        f"{release}: {item}"
        for release, items in published.items()
        for item in items
        if item not in proposed.get(release, [])
    ]
    if removed:
        raise PublishError(
            "Export would remove dated CHANGELOG.md history; dated release notes are append-only: "
            + "; ".join(removed)
        )


def existing_pr(repo: str, branch: str) -> str:
    result = run(
        ["gh", "pr", "list", "--repo", repo, "--head", branch, "--state", "open", "--json", "url", "--jq", ".[0].url"],
    )
    return result.stdout.strip()


def open_publication_pr(repo: str) -> str:
    result = run(
        [
            "gh", "pr", "list", "--repo", repo, "--state", "open",
            "--json", "url,headRefName",
            "--jq", '.[] | select((.headRefName | startswith("codex/")) or (.headRefName | startswith("automation/framework-sync-"))) | .url',
        ],
    )
    return result.stdout.splitlines()[0].strip() if result.stdout.strip() else ""


def create_pr(repo: str, branch: str, base: str, assignee: str, week: str) -> str:
    body = (
        "## What changed\n\n"
        "Automated allowlist-only synchronization of the reusable SecondBrain framework.\n\n"
        "## Privacy boundary\n\n"
        "The exporter denied personal vault paths and scanned staged text for host paths, "
        "identifiers, and email addresses before publication.\n\n"
        "## Validation\n\n"
        "- Python tools compiled\n"
        "- Clean-vault installation completed\n"
        "- Wiki and DTM structural lint passed\n"
    )
    result = run(
        [
            "gh", "pr", "create", "--repo", repo, "--draft", "--base", base,
            "--head", branch, "--assignee", assignee,
            "--title", f"[automation] Sync SecondBrain framework ({week})",
            "--body", body,
        ]
    )
    return result.stdout.strip()


def publish_staged(target: Path, staging: Path, fingerprint: str, repo: str, assignee: str, base: str) -> int:
    target = target.expanduser().resolve()
    staging = staging.resolve()
    if target == staging or target in staging.parents or staging in target.parents:
        raise PublishError("Staging and public checkout must be separate")
    if tree_digest(staging) != fingerprint:
        raise PublishError("Staged export fingerprint mismatch")
    assert_target(target)
    if git(target, "status", "--porcelain", "--ignored").stdout.strip():
        raise PublishError("Public checkout has uncommitted or ignored files; refusing automated publication")

    git(target, "fetch", "origin", "--prune")
    git(target, "switch", base)
    git(target, "pull", "--ff-only", "origin", base)

    validate_changelog_history(target, staging)
    if fingerprint == repository_digest(target):
        print("No meaningful framework changes; no branch, commit, or PR created.")
        return 0

    validate_export(staging)

    pending = open_publication_pr(repo)
    if pending:
        print(f"Publication review already open; deferring a new branch: {pending}")
        return 0

    today = dt.date.today()
    week = f"{today.isocalendar().year}-W{today.isocalendar().week:02d}"
    branch = f"automation/framework-sync-{week.lower()}-{fingerprint[:8]}"
    remote = git(
        target, "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{branch}", check=False
    )
    if remote.returncode == 0:
        url = existing_pr(repo, branch)
        if url:
            print(f"Publication already exists: {url}")
            return 0
        url = create_pr(repo, branch, base, assignee, week)
        print(f"Created missing draft PR for existing branch: {url}")
        return 0

    git(target, "switch", "-c", branch)
    replace_worktree(target, staging)
    git(target, "add", "-A")
    if git(target, "diff", "--cached", "--quiet", check=False).returncode == 0:
        print("No meaningful staged changes; no commit or PR created.")
        return 0
    git(target, "commit", "-m", f"Sync SecondBrain framework ({week})")
    git(target, "push", "-u", "origin", branch)
    url = create_pr(repo, branch, base, assignee, week)
    print(f"Published draft PR: {url}")
    return 0


REMOTE_RECEIVER = """
import importlib.util, pathlib, sys, tarfile, tempfile
sys.dont_write_bytecode = True
with tempfile.TemporaryDirectory(prefix='secondbrain-received-') as temporary:
    root = pathlib.Path(temporary)
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as archive:
        for member in archive:
            if not member.isfile() or member.name.startswith('/') or '..' in pathlib.PurePosixPath(member.name).parts:
                raise ValueError('Unsafe export archive member')
            archive.extract(member, root, filter='data')
    sys.path.insert(0, str(root / 'framework' / 'tools'))
    from publish_framework import publish_staged
    sys.exit(publish_staged(pathlib.Path(sys.argv[1]), root, sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]))
"""


def publish(target: Path, repo: str, assignee: str, base: str, ssh_host: str | None = None) -> int:
    with tempfile.TemporaryDirectory(prefix="secondbrain-export-") as temporary:
        staging = Path(temporary)
        fingerprint = export_framework(staging)
        validate_export(staging)
        if tree_digest(staging) != fingerprint:
            raise PublishError("Validation changed the staged export")
        if not ssh_host:
            return publish_staged(target, staging, fingerprint, repo, assignee, base)
        if ssh_host.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_.@-]+", ssh_host):
            raise PublishError("Invalid SSH host")
        with tempfile.TemporaryFile() as archive_file:
            with tarfile.open(fileobj=archive_file, mode="w") as archive:
                for path in staged_files(staging):
                    archive.add(path, arcname=path.relative_to(staging).as_posix(), recursive=False)
            archive_file.seek(0)
            command = shlex.join(["python3", "-c", REMOTE_RECEIVER, str(target), fingerprint, repo, assignee, base])
            result = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", ssh_host, command],
                                    stdin=archive_file, text=True, capture_output=True)
            if result.returncode:
                raise PublishError(f"Remote publication failed: {result.stderr.strip() or result.stdout.strip()}")
            print(result.stdout, end="")
            return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--repo", required=True, help="GitHub owner/repository")
    parser.add_argument("--assignee", required=True)
    parser.add_argument("--base", default="main")
    parser.add_argument("--ssh-host", help="SSH host holding the separate public checkout")
    args = parser.parse_args()
    try:
        return publish(args.target, args.repo, args.assignee, args.base, args.ssh_host)
    except (ExportError, PublishError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
