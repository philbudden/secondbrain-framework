from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dtm_module():
    path = ROOT / "framework" / "tools" / "dtm.py"
    spec = importlib.util.spec_from_file_location("secondbrain_dtm", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_contracts_module():
    path = ROOT / "framework" / "tools" / "contracts.py"
    spec = importlib.util.spec_from_file_location("secondbrain_contracts", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_publisher_module():
    tools = str(ROOT / "framework" / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import publish_framework

    return publish_framework


class ObsidianConfigurationTests(unittest.TestCase):
    def test_templates_and_daily_notes_match_installed_layout(self):
        obsidian = ROOT / "framework" / "obsidian"
        templates = json.loads((obsidian / "templates.json").read_text())
        daily = json.loads((obsidian / "daily-notes.json").read_text())

        self.assertEqual(templates["folder"], "templates")
        self.assertEqual(daily["folder"], "daily")
        self.assertEqual(daily["format"], "YYYY-MM-DD")
        self.assertEqual(daily["template"], "templates/daily-note")


class ChangelogTests(unittest.TestCase):
    def test_keep_a_changelog_sections_are_nested_under_dates(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        current_section = None
        dated_section = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\]$")
        keep_a_changelog_heading = re.compile(
            r"^### (Added|Changed|Deprecated|Removed|Fixed|Security)$"
        )

        for line_number, line in enumerate(changelog.splitlines(), start=1):
            if line.startswith("## "):
                current_section = line
            if keep_a_changelog_heading.match(line):
                self.assertIsNotNone(current_section, f"{line} at line {line_number} has no parent section")
                self.assertRegex(
                    current_section,
                    dated_section,
                    f"{line} at line {line_number} must be nested under ## [YYYY-MM-DD], not {current_section}",
                )

    def test_releases_retain_their_dated_items(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        september_15 = changelog.split("## [2026-09-15]", maxsplit=1)[1].split("## [", maxsplit=1)[0]
        september_20 = changelog.split("## [2026-09-20]", maxsplit=1)[1].split("## [", maxsplit=1)[0]

        self.assertIn(
            "- Publish workspace-index generation and lint tooling, with regression coverage for project and work indexes.",
            september_15,
        )
        self.assertIn(
            "- Three synthetic behavioural fixtures for non-DTM Daily Note write authority, voice-draft exclusion, and raw-archive filename collisions, with a harness-neutral evaluator for observable filesystem and trace outcomes.",
            september_20,
        )

    def test_publication_guard_rejects_removed_dated_item(self):
        publisher = load_publisher_module()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            staging = root / "staging"
            target.mkdir()
            staging.mkdir()
            target_changelog = "# Changelog\n\n## [2026-09-15]\n\n### Added\n\n- Retained item.\n"
            (target / "CHANGELOG.md").write_text(target_changelog, encoding="utf-8")
            (staging / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")

            with self.assertRaises(publisher.PublishError):
                publisher.validate_changelog_history(target, staging)


class BehaviourContractTests(unittest.TestCase):
    def test_behaviour_inventory_is_valid_and_covers_core_boundaries(self):
        contracts = load_contracts_module()
        inventory = json.loads(
            (ROOT / "framework" / "contracts" / "behaviour-inventory.json").read_text(encoding="utf-8")
        )
        errors, warnings = contracts.validate_inventory(inventory)
        behaviours = {item["id"]: item for item in inventory["behaviours"]}

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertIn("role-routing", behaviours)
        self.assertIn("raw-source-lifecycle", behaviours)
        self.assertIn("publication-privacy-boundary", behaviours)
        self.assertIn("harness-adapters", behaviours)
        self.assertEqual(behaviours["publication-privacy-boundary"]["severity"], "critical")


class SkillPackagingTests(unittest.TestCase):
    def test_portable_role_entry_and_handoff(self):
        skills = ROOT / 'framework' / 'skills'
        entry = (skills / 'dtm' / 'SKILL.md').read_text()
        handoff = (skills / 'dtm-handoff' / 'SKILL.md').read_text()
        self.assertIn('DTM.md', entry)
        self.assertIn('task-envelope-contract.json', handoff)
        self.assertIn('user', handoff)
        self.assertNotIn('codex queue', handoff)
        self.assertFalse(list(skills.rglob('openai.yaml')))

    def test_voice_skills_separate_eligible_corpora(self):
        skills = ROOT / 'framework' / 'skills'
        blog = (skills / 'blog-voice' / 'SKILL.md').read_text()
        documents = (skills / 'document-voice' / 'SKILL.md').read_text()
        for expected in ('writing/ready/', 'writing/published/', 'Never inspect drafts'):
            self.assertIn(expected, blog)
        for expected in ('documents/final/', 'Never inspect drafts'):
            self.assertIn(expected, documents)
        self.assertNotIn('documents/', blog)
        self.assertNotIn('writing/ready/', documents)
        self.assertNotIn('writing/published/', documents)
        self.assertFalse((skills / 'voice').exists())

    def test_shared_voice_rules_ship_with_core(self):
        rules = ROOT / 'framework' / 'voice' / 'anti-ai-style-rules.md'
        self.assertTrue(rules.is_file())
        blog = (ROOT / 'framework' / 'skills' / 'blog-voice' / 'SKILL.md').read_text()
        documents = (ROOT / 'framework' / 'skills' / 'document-voice' / 'SKILL.md').read_text()
        self.assertIn('voice/anti-ai-style-rules.md', blog)
        self.assertIn('voice/anti-ai-style-rules.md', documents)

    def test_document_procedures_remain_available(self):
        skills = ROOT / 'framework' / 'skills'
        pdf = (skills / 'markdown-to-pdf' / 'SKILL.md').read_text()
        resolution = (skills / 'resolve-document-items' / 'SKILL.md').read_text()
        self.assertIn('tools/document_deliverables.py pdf', pdf)
        self.assertIn('Ask exactly one primary question at a time.', resolution)

class RecurrenceSafetyTests(unittest.TestCase):
    def test_invalid_rule_fails_before_rollover_mutates_notes(self):
        dtm = load_dtm_module()
        today = date(2030, 1, 2)
        yesterday = today - timedelta(days=1)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            daily = root / "daily"
            daily.mkdir()
            previous = daily / f"{yesterday.isoformat()}.md"
            previous.write_text("---\nstatus: open\n---\n", encoding="utf-8")
            recurrence = root / "recurring-tasks.json"
            recurrence.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "tasks": [
                            {
                                "id": "missing-task",
                                "area": "personal",
                                "enabled": True,
                                "schedule": {"frequency": "daily"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            dtm.DAILY = daily
            dtm.RECURRENCE = recurrence

            with self.assertRaises(dtm.DTMError):
                dtm.rollover(today)

            self.assertIn("status: open", previous.read_text(encoding="utf-8"))
            self.assertFalse((daily / f"{today.isoformat()}.md").exists())

    def test_rollover_does_not_carry_incomplete_recurring_schedule_items_to_non_applicable_days(self):
        dtm = load_dtm_module()
        saturday = date(2030, 1, 5)
        friday = saturday - timedelta(days=1)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            daily = root / "daily"
            daily.mkdir()
            previous = daily / f"{friday.isoformat()}.md"
            previous.write_text(
                "\n".join(
                    [
                        "---",
                        f"title: Daily Note — {friday.isoformat()}",
                        "type: daily-note",
                        f"date: {friday.isoformat()}",
                        "status: open",
                        "---",
                        "",
                        "## Previous Day",
                        "",
                        "Previous note: [[daily/2029-01-03|2029-01-03]]",
                        "",
                        "## Focus",
                        "",
                        "1. Finish Friday work.",
                        "",
                        "## Blockers",
                        "",
                        "<!-- none -->",
                        "",
                        "## Personal To-Do",
                        "",
                        "<!-- none -->",
                        "",
                        "## Professional To-Do",
                        "",
                        "<!-- none -->",
                        "",
                        "## Schedule & Recurring",
                        "",
                        "- [ ] Weekday recurring item <!-- recurring:weekday-rule -->",
                        "- [ ] One-off carryable schedule item",
                        "",
                        "## Notes & Activity",
                        "",
                        "- 17:00 — DTM — Wrapped up Friday.",
                        "",
                        "## Decisions",
                        "",
                        "<!-- none -->",
                        "",
                        "## References",
                        "",
                        "<!-- none -->",
                        "",
                        "## Open Questions",
                        "",
                        "<!-- none -->",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            recurrence = root / "recurring-tasks.json"
            recurrence.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "tasks": [
                            {
                                "id": "weekday-rule",
                                "task": "Weekday recurring item",
                                "area": "schedule",
                                "enabled": True,
                                "schedule": {
                                    "frequency": "weekly",
                                    "weekdays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                                },
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            dtm.DAILY = daily
            dtm.RECURRENCE = recurrence

            dtm.rollover(saturday)

            created = (daily / f"{saturday.isoformat()}.md").read_text(encoding="utf-8")
            self.assertIn("- [ ] One-off carryable schedule item", created)
            self.assertNotIn("weekday-rule", created)
            self.assertIn(
                "## Schedule & Recurring\n\n- [ ] One-off carryable schedule item",
                created,
            )


def load_installer():
    path = ROOT / "install.py"
    spec = importlib.util.spec_from_file_location("secondbrain_installer", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_components_tool():
    path = ROOT / "framework" / "tools" / "components.py"
    spec = importlib.util.spec_from_file_location("secondbrain_components_tool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class InstallerTests(unittest.TestCase):
    def run_install(self, vault: Path, modules: list[str], force: bool = False, dry_run: bool = False) -> int:
        installer = load_installer()
        with contextlib.redirect_stdout(io.StringIO()):
            return installer.install(vault, modules, force, dry_run)

    def run_tool(self, vault: Path, *command: str) -> None:
        result = subprocess.run(("python3", *command), cwd=vault, capture_output=True, text=True, check=False)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def validate_installed_state(self, vault: Path) -> None:
        components = load_components_tool()
        state = json.loads((vault / "contracts" / "installed-state.json").read_text(encoding="utf-8"))
        manifests = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((vault / "contracts" / "components").glob("*.json"))]
        self.assertEqual([], components.validate_state(state, manifests))
        self.assertEqual([], components.validate_bundle(manifests, {item["id"] for item in manifests}))

    def test_core_only_install_is_coherent(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            for required in (
                "AGENTS.md", "DTM.md", "roles/knowledge.md",
                "tools/dtm.py", "tools/wiki.py", "tools/workspaces.py", "tools/task_envelopes.py", "tools/components.py",
                "skills/dtm/SKILL.md", "skills/dtm-handoff/SKILL.md", "skills/thinking-interview/SKILL.md", "skills/pdf-to-markdown/SKILL.md",
                "automation-definitions/dtm-daily-rollover.json", "automation-definitions/knowledge-agent-raw-inbox.json",
                "voice/anti-ai-style-rules.md", "templates/voice-pack.md",
                ".obsidian/app.json", ".obsidian/daily-notes.json", ".obsidian/templates.json",
                ".opencode/agents/dtm.md", ".opencode/agents/knowledge.md",
                "wiki/index.md", "wiki/overview.md", "projects/README.md", "work/README.md", "log.md",
                "dtm/README.md", "dtm/recurring-tasks.json",
                "start-here.md", "contracts/installed-state.json", "contracts/components/core.json",
            ):
                self.assertTrue((vault / required).is_file(), required)
            for absent in (
                "roles/writing.md", "roles/documents.md", "roles/coding.md", "roles/research.md",
                "skills/blog-voice", "skills/document-voice", "skills/voice",
                "tools/writing.py", "tools/documents.py", "tools/decks.py", "tools/marp-chrome",
                "automation-definitions/writing-publisher.json", "automation-definitions/weekly-diary-draft.json",
                "automation-definitions/framework-weekly-publication.json",
                ".opencode/agents/writing.md", ".opencode/agents/coding.md", ".opencode/agents/research.md", ".opencode/agents/documents.md",
                "writing", "documents",
            ):
                self.assertFalse((vault / absent).exists(), absent)
            config = json.loads((vault / ".opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual({"dtm", "knowledge"}, set(config["agents"]))
            start_here = (vault / "start-here.md").read_text(encoding="utf-8")
            self.assertIn("<!-- secondbrain:capabilities:start -->", start_here)
            self.assertIn("- [[wiki/index|Knowledge]]", start_here)
            self.assertNotIn("[[writing/index|Writing]]", start_here)
            state = json.loads((vault / "contracts/installed-state.json").read_text(encoding="utf-8"))
            self.assertEqual(["core"], [entry["id"] for entry in state["installed_components"]])
            self.validate_installed_state(vault)
            self.run_tool(vault, "tools/components.py", "lint")
            self.run_tool(vault, "tools/wiki.py", "lint")

    def test_full_install_composes_all_components(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core", "coding", "research", "writing", "documents"]))
            for required in (
                "roles/coding.md", "roles/research.md", "roles/writing.md", "roles/documents.md",
                "tools/writing.py", "tools/documents.py", "tools/document_deliverables.py", "tools/decks.py", "tools/marp-chrome",
                "skills/blog-voice/SKILL.md", "skills/document-voice/SKILL.md",
                "skills/markdown-to-pdf/SKILL.md", "skills/resolve-document-items/SKILL.md",
                "templates/writing-piece.md", "templates/document-piece.md", "templates/marp-deck.md", "templates/marp-themes/secondbrain.css",
                "automation-definitions/weekly-diary-draft.json", "automation-definitions/writing-publisher.json",
                ".opencode/agents/coding.md", ".opencode/agents/research.md", ".opencode/agents/writing.md", ".opencode/agents/documents.md",
                "writing/README.md", "writing/index.md", "writing/log.md", "writing/voice/voice-pack.md",
                "writing/drafts", "writing/ready", "writing/published", "writing/archive", "writing/voice",
                "documents/README.md", "documents/index.md", "documents/deliverables/README.md",
                "documents/drafts", "documents/final", "documents/deliverables", "documents/reference", "documents/voice",
            ):
                self.assertTrue((vault / required).exists(), required)
            self.assertFalse((vault / "automation-definitions/framework-weekly-publication.json").exists())
            config = json.loads((vault / ".opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual({"dtm", "knowledge", "coding", "research", "writing", "documents"}, set(config["agents"]))
            start_here = (vault / "start-here.md").read_text(encoding="utf-8")
            for expected in ("- [[wiki/index|Knowledge]]", "- [[writing/index|Writing]]", "- [[documents/index|Documents]]"):
                self.assertIn(expected, start_here)
            state = json.loads((vault / "contracts/installed-state.json").read_text(encoding="utf-8"))
            self.assertEqual(["core", "coding", "documents", "research", "writing"], [entry["id"] for entry in state["installed_components"]])
            self.validate_installed_state(vault)
            self.run_tool(vault, "tools/writing.py", "lint")
            self.run_tool(vault, "tools/documents.py", "lint")

    def test_module_install_adds_only_that_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["writing"]))
            self.assertTrue((vault / "roles/writing.md").is_file())
            self.assertTrue((vault / "skills/blog-voice/SKILL.md").is_file())
            self.assertTrue((vault / "writing/index.md").is_file())
            self.assertFalse((vault / "roles/documents.md").exists())
            self.assertFalse((vault / "documents/index.md").exists())
            config = json.loads((vault / ".opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual({"dtm", "knowledge", "writing"}, set(config["agents"]))
            start_here = (vault / "start-here.md").read_text(encoding="utf-8")
            self.assertIn("- [[writing/index|Writing]]", start_here)
            self.assertNotIn("- [[documents/index|Documents]]", start_here)

    def test_force_replaces_managed_but_never_seeds(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            (vault / "AGENTS.md").write_text("user-modified governance\n", encoding="utf-8")
            (vault / "projects/README.md").write_text("user-modified projects readme\n", encoding="utf-8")
            self.assertEqual(0, self.run_install(vault, ["core"]))
            self.assertEqual("user-modified governance\n", (vault / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertEqual(0, self.run_install(vault, ["core"], force=True))
            self.assertEqual((ROOT / "framework" / "AGENTS.md").read_text(encoding="utf-8"), (vault / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertEqual("user-modified projects readme\n", (vault / "projects/README.md").read_text(encoding="utf-8"))

    def test_start_here_region_is_regenerated_and_surroundings_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            start_here = vault / "start-here.md"
            text = start_here.read_text(encoding="utf-8")
            self.assertIn("<!-- secondbrain:capabilities:end -->", text)
            start_here.write_text(text.replace("- [[wiki/index|Knowledge]]", "- [[wiki/index|Knowledge]]\n- [[custom|Custom]]"), encoding="utf-8")
            self.assertEqual(0, self.run_install(vault, ["core"]))
            updated = start_here.read_text(encoding="utf-8")
            self.assertNotIn("[[custom|Custom]]", updated)
            self.assertIn("Landing note for this SecondBrain vault", updated)
            unmarked = Path(temporary) / "unmarked"
            unmarked.mkdir()
            (unmarked / "start-here.md").write_text("# Start Here\n\nPersonal page.\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(0, self.run_install(unmarked, ["core"]))
            self.assertEqual("# Start Here\n\nPersonal page.\n", (unmarked / "start-here.md").read_text(encoding="utf-8"))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"], dry_run=True))
            self.assertFalse(vault.exists())

    def test_unknown_module_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(2, self.run_install(vault, ["nonexistent"]))
            self.assertFalse(vault.exists())

    def test_unmergeable_opencode_config_aborts_instead_of_overwriting(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            (vault / ".opencode").mkdir(parents=True)
            config_path = vault / ".opencode" / "opencode.json"
            for content, expected in (("{not json", "Cannot parse"), ('["not-an-object"]', "JSON object")):
                config_path.write_text(content, encoding="utf-8")
                before = config_path.read_bytes()
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(2, self.run_install(vault, ["core"]))
                self.assertIn(expected, err.getvalue())
                self.assertEqual(before, config_path.read_bytes())

    def test_existing_opencode_lists_receive_missing_base_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            (vault / ".opencode").mkdir(parents=True)
            (vault / ".opencode" / "opencode.json").write_text(json.dumps({
                "skills": ["./custom-skills"],
                "policies": [{"action": "tool.use", "resource": "edit:secret/*", "effect": "deny"}],
            }), encoding="utf-8")
            self.assertEqual(0, self.run_install(vault, ["core"]))
            config = json.loads((vault / ".opencode" / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(["./custom-skills", "./skills"], config["skills"])
            self.assertIn({"action": "tool.use", "resource": "edit:secret/*", "effect": "deny"}, config["policies"])
            self.assertIn({"action": "tool.use", "resource": "edit:daily/*", "effect": "deny"}, config["policies"])
            self.assertIn({"action": "tool.use", "resource": "edit:*/daily/*", "effect": "deny"}, config["policies"])

    def test_non_list_opencode_value_is_preserved_with_warning(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            (vault / ".opencode").mkdir(parents=True)
            (vault / ".opencode" / "opencode.json").write_text(json.dumps({"policies": "not-a-list"}), encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(0, self.run_install(vault, ["core"]))
            self.assertIn("not a list", err.getvalue())
            config = json.loads((vault / ".opencode" / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual("not-a-list", config["policies"])

    def test_symlinked_vault_directory_aborts_before_writing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            vault = root / "vault"
            outside = root / "outside"
            outside.mkdir()
            (vault).mkdir()
            (vault / "tools").symlink_to(outside, target_is_directory=True)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(2, self.run_install(vault, ["core"]))
            self.assertIn("symlink", err.getvalue())
            self.assertEqual([], sorted(item.name for item in outside.iterdir()))
            self.assertEqual(["tools"], sorted(item.name for item in vault.iterdir()))

    def test_symlinked_generated_destination_aborts_before_writing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            vault = root / "vault"
            vault.mkdir()
            (vault / "start-here.md").symlink_to(root / "outside-start-here.md")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(2, self.run_install(vault, ["core"]))
            self.assertIn("is a symlink", err.getvalue())
            self.assertFalse((root / "outside-start-here.md").exists())
            self.assertEqual(["start-here.md"], sorted(item.name for item in vault.iterdir()))

    def test_start_here_region_splice_preserves_bytes_outside_region(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            start_here = vault / "start-here.md"
            text = start_here.read_text(encoding="utf-8")
            start_here.write_bytes(("Authored preamble.\r\n" + text.replace("\n", "\r\n") + "Authored closing.\r\n").encode("utf-8"))
            self.assertEqual(0, self.run_install(vault, ["core"]))
            after = start_here.read_bytes()
            self.assertTrue(after.startswith("Authored preamble.\r\n".encode("utf-8")))
            self.assertTrue(after.endswith("Authored closing.\r\n".encode("utf-8")))
            self.assertIn(b"- [[wiki/index|Knowledge]]\r\n", after)
            self.assertIn(b"<!-- secondbrain:capabilities:end -->\r\nAuthored closing.\r\n", after)

    def test_incremental_install_merges_previously_installed_components(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["writing"]))
            state = json.loads((vault / "contracts" / "installed-state.json").read_text(encoding="utf-8"))
            self.assertEqual(["core", "writing"], [entry["id"] for entry in state["installed_components"]])
            self.assertEqual(0, self.run_install(vault, ["documents"]))
            state = json.loads((vault / "contracts" / "installed-state.json").read_text(encoding="utf-8"))
            self.assertEqual(["core", "documents", "writing"], [entry["id"] for entry in state["installed_components"]])
            self.assertTrue((vault / "roles" / "writing.md").is_file())
            self.assertTrue((vault / "roles" / "documents.md").is_file())
            config = json.loads((vault / ".opencode" / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual({"dtm", "knowledge", "writing", "documents"}, set(config["agents"]))
            start_here = (vault / "start-here.md").read_text(encoding="utf-8")
            self.assertIn("- [[writing/index|Writing]]", start_here)
            self.assertIn("- [[documents/index|Documents]]", start_here)
            self.validate_installed_state(vault)

    def test_unmergeable_installed_state_aborts_instead_of_replacing(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            state_path = vault / "contracts" / "installed-state.json"
            state_path.write_text("{bad json", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(2, self.run_install(vault, ["core"]))
            self.assertIn("Cannot read existing", err.getvalue())
            state_path.write_text(json.dumps({
                "schema_version": 1,
                "installed_components": [{"id": "ghost", "source_revision": "0" * 40}],
                "resources": [],
            }), encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(2, self.run_install(vault, ["core"]))
            self.assertIn("unknown component", err.getvalue())

    def test_preserved_files_keep_previous_hash_baseline(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            state_path = vault / "contracts" / "installed-state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            sentinel = "b" * 64
            seed_sentinel = "c" * 64
            for item in state["resources"]:
                if item["path"] == "AGENTS.md":
                    item["last_managed_sha256"] = sentinel
                if item["path"] == "projects/README.md":
                    item["initial_sha256"] = seed_sentinel
            state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            self.assertEqual(0, self.run_install(vault, ["core"]))
            after = json.loads(state_path.read_text(encoding="utf-8"))
            records = {item["path"]: item for item in after["resources"]}
            self.assertEqual(sentinel, records["AGENTS.md"]["last_managed_sha256"])
            self.assertEqual(seed_sentinel, records["projects/README.md"]["initial_sha256"])
            self.assertEqual((ROOT / "framework" / "AGENTS.md").read_bytes(), (vault / "AGENTS.md").read_bytes())

    def test_untracked_existing_file_baselines_to_destination_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault = Path(temporary) / "vault"
            self.assertEqual(0, self.run_install(vault, ["core"]))
            (vault / "AGENTS.md").write_text("user-modified governance\n", encoding="utf-8")
            (vault / "contracts" / "installed-state.json").unlink()
            self.assertEqual(0, self.run_install(vault, ["core"]))
            after = json.loads((vault / "contracts" / "installed-state.json").read_text(encoding="utf-8"))
            records = {item["path"]: item for item in after["resources"]}
            expected = hashlib.sha256(b"user-modified governance\n").hexdigest()
            self.assertEqual(expected, records["AGENTS.md"]["last_managed_sha256"])
            self.assertEqual("user-modified governance\n", (vault / "AGENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
