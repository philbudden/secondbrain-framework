#!/usr/bin/env python3
"""Install selected SecondBrain components into an Obsidian vault without Git.

Installation is manifest-driven: each component under framework/contracts/components
declares its files, workspace directories, seed files and contributions. Core is
always installed; optional capability modules are selected with --modules and pull
in Core automatically. Installation never activates automations, changes agent
selection, configures inference or grants permissions. Managed files are replaced
only with --force; seed files are never overwritten; start-here.md is rendered
only inside its capabilities markers when they exist, or created with them.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Installing must never leave bytecode caches in the framework tree.
sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent
FRAMEWORK = REPO / "framework"
COMPONENTS_DIR = FRAMEWORK / "contracts" / "components"
STATE_TARGET = "contracts/installed-state.json"
START_HERE = "start-here.md"
OPENCODE_TARGET = ".opencode/opencode.json"
REGION_ID = "capabilities"
RENDERER_VERSION = 1
START = "<!-- secondbrain:capabilities:start -->"
END = "<!-- secondbrain:capabilities:end -->"
# Characters str.splitlines() treats as line boundaries, used to locate the
# marker lines while preserving each line's own terminator.
LINE_BOUNDARY_CHARS = "\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029"
HASH_RE = re.compile(r"^[a-f0-9]{64}$")
BASE_OPENCODE = {
    "$schema": "https://opencode.ai/config.json",
    "skills": ["./skills"],
    "policies": [
        {"action": "tool.use", "resource": "edit:daily/*", "effect": "deny"},
        {"action": "tool.use", "resource": "edit:*/daily/*", "effect": "deny"},
    ],
}
AGENT_PERMISSION = {"action": "shell", "resource": "*", "effect": "ask"}


class InstallError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        content = path.read_bytes()
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def source_revision() -> str:
    """Exact Git HEAD when available, else a deterministic content digest."""
    try:
        result = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        revision = result.stdout.strip()
        if result.returncode == 0 and len(revision) == 40 and all(c in "0123456789abcdef" for c in revision):
            return revision
    except (OSError, subprocess.SubprocessError):
        pass
    return tree_digest(FRAMEWORK)


def load_components_module():
    path = FRAMEWORK / "tools" / "components.py"
    spec = importlib.util.spec_from_file_location("secondbrain_components", path)
    if spec is None or spec.loader is None:
        raise InstallError(f"Cannot load component validator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_manifests() -> dict[str, dict]:
    if not COMPONENTS_DIR.is_dir():
        raise InstallError(f"Component manifests missing: {COMPONENTS_DIR}")
    manifests: dict[str, dict] = {}
    for path in sorted(COMPONENTS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise InstallError(f"Malformed component manifest: {path}")
        manifests[data["id"]] = data
    if "core" not in manifests:
        raise InstallError("Core component manifest missing")
    return manifests


def resolve_selection(manifests: dict[str, dict], requested: list[str]) -> list[str]:
    selected: set[str] = {"core"}
    pending = list(requested)
    while pending:
        cid = pending.pop()
        if cid in selected:
            continue
        if cid not in manifests:
            raise InstallError(f"Unknown component: {cid}")
        selected.add(cid)
        pending.extend(manifests[cid].get("requires", []))
    return ["core"] + sorted(selected - {"core"})


def copy_or_preserve(source: Path, destination: Path, *, force: bool, dry_run: bool) -> str:
    """Copy a framework file. Returns 'wrote', 'would write' or 'preserve'."""
    if destination.exists():
        if not force:
            print(f"preserve {destination}")
            return "preserve"
        if dry_run:
            print(f"would write {destination}")
            return "would write"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        print(f"wrote {destination}")
        return "wrote"
    if dry_run:
        print(f"would write {destination}")
        return "would write"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    print(f"wrote {destination}")
    return "wrote"


def seed_or_preserve(source: Path, destination: Path, *, dry_run: bool) -> str:
    """Seed a workspace file once; existing user content is never overwritten."""
    if destination.exists():
        print(f"preserve {destination}")
        return "preserve"
    if dry_run:
        print(f"would write {destination}")
        return "would write"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    print(f"wrote {destination}")
    return "wrote"


def load_opencode_config(path: Path) -> dict:
    """Load an existing OpenCode configuration, failing closed.

    A configuration that cannot be read, parsed, or that is not a JSON object
    cannot be merged safely, so installation aborts rather than replacing user
    settings with the base configuration.
    """
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise InstallError(f"Cannot read {OPENCODE_TARGET}: {exc}; leaving it untouched") from exc
    except ValueError as exc:
        raise InstallError(f"Cannot parse {OPENCODE_TARGET}: {exc}; leaving it untouched") from exc
    if not isinstance(loaded, dict):
        raise InstallError(f"{OPENCODE_TARGET} must contain a JSON object; leaving it untouched")
    return loaded


def merge_base_entries(config: dict) -> None:
    """Add missing base configuration entries without discarding user settings.

    List keys (skills, policies) are merged item by item so an unrelated
    existing entry cannot suppress the base Daily Note deny rules or the
    ./skills discovery path. A non-list user value is preserved with a warning.
    """
    for key, value in BASE_OPENCODE.items():
        existing = config.get(key)
        if existing is None:
            config[key] = list(value) if isinstance(value, list) else value
            continue
        if not isinstance(value, list):
            continue
        if not isinstance(existing, list):
            print(
                f"WARNING: {OPENCODE_TARGET} {key} is not a list; keeping the existing value and skipping base entries",
                file=sys.stderr,
            )
            continue
        merged = list(existing)
        seen = {json.dumps(item, sort_keys=True, ensure_ascii=False) for item in merged}
        for item in value:
            fingerprint = json.dumps(item, sort_keys=True, ensure_ascii=False)
            if fingerprint not in seen:
                seen.add(fingerprint)
                merged.append(item)
        config[key] = merged


def reject_symlinked_destination(vault: Path, relative: str) -> None:
    """Refuse a generated write whose path or any parent directory is a symlink."""
    candidate = vault
    for part in Path(relative).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise InstallError(f"Refusing to write generated {relative}: {candidate} is a symlink")


def load_previous_state(vault: Path) -> dict:
    """Read the existing installed-state record for an incremental merge.

    Fails closed: an unreadable, corrupt or structurally unexpected state file
    aborts the install rather than being silently replaced.
    """
    state_path = vault / STATE_TARGET
    if not state_path.exists():
        return {}
    try:
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallError(f"Cannot read existing {STATE_TARGET}: {exc}") from exc
    if not isinstance(loaded, dict) or loaded.get("schema_version") != 1:
        raise InstallError(f"Cannot merge into {STATE_TARGET}: unexpected state structure")
    if not isinstance(loaded.get("installed_components"), list):
        raise InstallError(f"Cannot merge into {STATE_TARGET}: installed_components must be a list")
    return loaded


def recorded_baseline(
    outcome: str,
    source: Path,
    destination: Path,
    previous: dict | None,
    *,
    component: str,
    ownership: str,
    source_path: str,
    hash_key: str,
) -> str:
    """Hash to record for a file resource.

    Written files record the source hash. A preserved file was never updated
    with the incoming bytes, so it keeps the previous installed baseline from
    the state record; a pre-existing untracked file falls back to hashing the
    destination bytes.
    """
    if outcome != "preserve":
        return sha256_file(source)
    if (
        previous is not None
        and previous.get("component") == component
        and previous.get("ownership") == ownership
        and previous.get("source") == source_path
    ):
        value = previous.get(hash_key)
        if isinstance(value, str) and HASH_RE.fullmatch(value):
            return value
    if destination.is_file():
        return sha256_file(destination)
    return sha256_file(source)


def render_start_here(
    vault: Path,
    order: list[str],
    manifests: dict[str, dict],
    components,
    revision: str,
    dry_run: bool,
) -> dict | None:
    links: list[str] = []
    for cid in order:
        for entry in manifests[cid].get("contributions", {}).get("navigation", []):
            target = entry["target"]
            if target.endswith(".md"):
                target = target[: -len(".md")]
            links.append(f"- [[{target}|{entry['label']}]]")
    start_here = vault / START_HERE
    if start_here.exists():
        # Byte-preserving splice: read without newline translation and replace
        # only the marker-delimited region, so authored text outside the region
        # — including CRLF line endings — survives exactly.
        text = start_here.read_bytes().decode("utf-8")
        if components.validate_navigation_region(text):
            print(
                f"WARNING: {START_HERE} has no valid capabilities markers; leaving it untouched",
                file=sys.stderr,
            )
            return None
        lines = text.splitlines(keepends=True)
        starts = [i for i, line in enumerate(lines) if line.strip(LINE_BOUNDARY_CHARS) == START]
        ends = [i for i, line in enumerate(lines) if line.strip(LINE_BOUNDARY_CHARS) == END]
        if not starts or not ends:
            print(
                f"WARNING: {START_HERE} has no valid capabilities markers; leaving it untouched",
                file=sys.stderr,
            )
            return None
        start_line = lines[starts[0]]
        ending = start_line[len(START):] or "\n"
        new_text = "".join(
            lines[: starts[0] + 1]
            + [link + ending for link in links]
            + lines[ends[0] :]
        )
        if components.validate_navigation_region(new_text):
            print(f"WARNING: rendered {START_HERE} failed validation; leaving it untouched", file=sys.stderr)
            return None
        if dry_run:
            print(f"would render capabilities region in {start_here}")
        else:
            start_here.write_bytes(new_text.encode("utf-8"))
            print(f"rendered {start_here}")
        return {
            "path": START_HERE,
            "component": "core",
            "ownership": "generated-region",
            "source_revision": revision,
            "region_id": REGION_ID,
            "renderer_version": RENDERER_VERSION,
            "last_managed_sha256": sha256_text(new_text),
        }
    content = (
        "# Start Here\n\n"
        "Landing note for this SecondBrain vault. Everything outside the marked region is yours to keep;\n"
        "the region below is generated from the installed components.\n\n"
        "## Capabilities\n\n" + "\n".join([START, *links, END]) + "\n"
    )
    if components.validate_navigation_region(content):
        raise InstallError("Generated start-here.md failed navigation-region validation")
    if dry_run:
        print(f"would write {start_here}")
    else:
        start_here.write_text(content, encoding="utf-8")
        print(f"wrote {start_here}")
    return {
        "path": START_HERE,
        "component": "core",
        "ownership": "generated-region",
        "source_revision": revision,
        "region_id": REGION_ID,
        "renderer_version": RENDERER_VERSION,
        "last_managed_sha256": sha256_text(content),
    }


def compose_opencode(
    vault: Path,
    order: list[str],
    manifests: dict[str, dict],
    revision: str,
    dry_run: bool,
) -> dict:
    agents: list[str] = []
    for cid in order:
        for mapping in manifests[cid].get("files", []):
            target = mapping["target"]
            if target.startswith(".opencode/agents/") and target.endswith(".md"):
                agents.append(Path(target).stem)
    opencode_path = vault / OPENCODE_TARGET
    config: dict = {}
    if opencode_path.exists():
        config = load_opencode_config(opencode_path)
    merge_base_entries(config)
    agent_block = config.get("agents")
    if not isinstance(agent_block, dict):
        agent_block = {}
    for name in agents:
        agent_block.setdefault(name, {"permissions": [dict(AGENT_PERMISSION)]})
    config["agents"] = agent_block
    content = json.dumps(config, indent=2) + "\n"
    if dry_run:
        print(f"would write {opencode_path}")
    else:
        opencode_path.parent.mkdir(parents=True, exist_ok=True)
        opencode_path.write_text(content, encoding="utf-8")
        print(f"wrote {opencode_path}")
    return {
        "path": OPENCODE_TARGET,
        "component": "core",
        "ownership": "generated-file",
        "source_revision": revision,
        "last_managed_sha256": sha256_text(content),
    }


def install(vault: Path, modules: list[str], force: bool, dry_run: bool) -> int:
    vault = vault.expanduser().resolve()
    if vault == REPO or REPO in vault.parents:
        print("Refusing to install inside the framework repository.", file=sys.stderr)
        return 2
    try:
        manifests = load_manifests()
        components = load_components_module()
        bundle_errors = components.validate_bundle(list(manifests.values()), set(manifests))
        if bundle_errors:
            raise InstallError(
                "Component manifests failed validation:\n"
                + "\n".join(f"- {error}" for error in bundle_errors)
            )
        # An incremental install merges with the previously installed set:
        # previously installed components stay installed and are reprocessed
        # against the current manifests, so no capability is silently dropped.
        previous_state = load_previous_state(vault)
        previously_installed: list[str] = []
        for entry in previous_state.get("installed_components", []):
            cid = entry.get("id") if isinstance(entry, dict) else None
            if not isinstance(cid, str) or cid not in manifests:
                raise InstallError(
                    f"Existing {STATE_TARGET} records unknown component {cid!r}; "
                    "repair or remove the state file before reinstalling"
                )
            previously_installed.append(cid)
        previous_resources: dict[str, dict] = {}
        for item in previous_state.get("resources", []):
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                previous_resources[item["path"].casefold()] = item
        order = resolve_selection(manifests, [*previously_installed, *modules])
        revision = source_revision()

        # Phase 1: fail closed on missing sources before writing anything.
        for cid in order:
            manifest = manifests[cid]
            for group, entries in (
                ("files", manifest.get("files", [])),
                ("workspace.seeds", manifest.get("workspace", {}).get("seeds", [])),
            ):
                for mapping in entries:
                    if not (FRAMEWORK / mapping["source"]).is_file():
                        raise InstallError(f"{cid}: missing {group} source {mapping['source']}")
            # Filesystem-aware validation: symlinked sources or vault targets
            # (including symlinked directories) would redirect writes outside
            # the intended roots, even without --force.
            manifest_errors = components.validate_manifest(
                manifest, source_root=FRAMEWORK, target_root=vault
            )
            if manifest_errors:
                raise InstallError(
                    f"{cid}: component manifest failed filesystem validation:\n"
                    + "\n".join(f"- {error}" for error in manifest_errors)
                )
        # Generated destinations are not manifest targets: reject symlinked
        # paths (the file itself or any parent directory) before any write.
        for generated in (START_HERE, OPENCODE_TARGET, STATE_TARGET):
            reject_symlinked_destination(vault, generated)
        # The OpenCode configuration must be mergeable before any write.
        opencode_path = vault / OPENCODE_TARGET
        if opencode_path.exists():
            load_opencode_config(opencode_path)

        if not dry_run:
            vault.mkdir(parents=True, exist_ok=True)

        # Phase 2: install files, directories and seeds per component.
        resources: list[dict] = []
        for cid in order:
            manifest = manifests[cid]
            for directory in manifest.get("workspace", {}).get("directories", []):
                target = vault / directory
                if dry_run:
                    print(f"would create directory {target}")
                else:
                    target.mkdir(parents=True, exist_ok=True)
            for mapping in manifest.get("files", []):
                source = FRAMEWORK / mapping["source"]
                destination = vault / mapping["target"]
                if mapping["ownership"] == "seed-user":
                    outcome = seed_or_preserve(source, destination, dry_run=dry_run)
                else:
                    outcome = copy_or_preserve(source, destination, force=force, dry_run=dry_run)
                resource = {
                    "path": mapping["target"],
                    "component": cid,
                    "ownership": mapping["ownership"],
                    "source": mapping["source"],
                    "source_revision": revision,
                }
                if mapping["ownership"] == "seed-user":
                    resource["initial_sha256"] = recorded_baseline(
                        outcome, source, destination,
                        previous_resources.get(mapping["target"].casefold()),
                        component=cid,
                        ownership=mapping["ownership"],
                        source_path=mapping["source"],
                        hash_key="initial_sha256",
                    )
                else:
                    resource["last_managed_sha256"] = recorded_baseline(
                        outcome, source, destination,
                        previous_resources.get(mapping["target"].casefold()),
                        component=cid,
                        ownership=mapping["ownership"],
                        source_path=mapping["source"],
                        hash_key="last_managed_sha256",
                    )
                resources.append(resource)
            for mapping in manifest.get("workspace", {}).get("seeds", []):
                source = FRAMEWORK / mapping["source"]
                destination = vault / mapping["target"]
                outcome = seed_or_preserve(source, destination, dry_run=dry_run)
                resources.append(
                    {
                        "path": mapping["target"],
                        "component": cid,
                        "ownership": mapping["ownership"],
                        "source": mapping["source"],
                        "source_revision": revision,
                        "initial_sha256": recorded_baseline(
                            outcome, source, destination,
                            previous_resources.get(mapping["target"].casefold()),
                            component=cid,
                            ownership=mapping["ownership"],
                            source_path=mapping["source"],
                            hash_key="initial_sha256",
                        ),
                    }
                )

        region = render_start_here(vault, order, manifests, components, revision, dry_run)
        if region is not None:
            resources.append(region)
        resources.append(compose_opencode(vault, order, manifests, revision, dry_run))

        state = {
            "schema_version": 1,
            "installed_components": [{"id": cid, "source_revision": revision} for cid in order],
            "resources": sorted(resources, key=lambda item: item["path"]),
        }
        state_errors = components.validate_state(state, [manifests[cid] for cid in order])
        if state_errors:
            raise InstallError(
                "Generated installed state failed validation:\n"
                + "\n".join(f"- {error}" for error in state_errors)
            )
        state_path = vault / STATE_TARGET
        if dry_run:
            print(f"would write {state_path}")
        else:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {state_path}")
        print(f"Installed components: {', '.join(order)}")
        print("Installation preview complete." if dry_run else "Installation complete.")
        return 0
    except (InstallError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, help="destination vault")
    parser.add_argument(
        "--modules",
        default="core",
        help="comma-separated components to install; core is always installed and dependencies resolve automatically",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace existing framework-managed files; seed files are never overwritten",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list", action="store_true", help="list available components and exit")
    args = parser.parse_args()
    try:
        manifests = load_manifests()
    except InstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.list:
        for cid in sorted(manifests):
            manifest = manifests[cid]
            requires = ", ".join(manifest.get("requires", [])) or "none"
            files = len(manifest.get("files", []))
            seeds = len(manifest.get("workspace", {}).get("seeds", []))
            print(f"{cid}: requires {requires}; {files} file(s), {seeds} seed(s)")
        return 0
    if args.vault is None:
        parser.error("--vault is required unless --list is used")
    modules = [item.strip() for item in args.modules.split(",") if item.strip()]
    return install(args.vault, modules, args.force, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())