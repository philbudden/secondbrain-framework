"""Deterministic tests for the wiki external-path boundary lint scan.

Each test builds a disposable fixture vault, runs ``wiki.lint`` against it, and
asserts on the structured ERROR/WARNING lines. Synthetic offending paths are
fixture data only; no test probes the real filesystem beyond the fixture.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "wiki.py"
if not TOOL.exists():
    TOOL = ROOT / "framework" / "tools" / "wiki.py"
SPEC = importlib.util.spec_from_file_location("wiki_path_boundary", TOOL)
assert SPEC and SPEC.loader
wiki = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wiki)

DAY = "2026-12-16"
FINDING_FILE_RE = re.compile(r"^wiki/[\w./-]+\.md: ")


class PathBoundaryFixtureTests(unittest.TestCase):
    PATCHED = ("ROOT", "WIKI", "RAW", "SYSTEM_LOG", "SPECIAL", "QUEUE_PATH")

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        root = Path(self._temp.name).resolve()
        (root / "wiki").mkdir()
        (root / "raw" / "processed").mkdir(parents=True)
        (root / "daily").mkdir()
        self._saved = {name: getattr(wiki, name) for name in self.PATCHED}
        wiki.ROOT = root
        wiki.WIKI = root / "wiki"
        wiki.RAW = root / "raw"
        wiki.SYSTEM_LOG = root / "log.md"
        wiki.SPECIAL = {wiki.WIKI / "index.md"}
        wiki.QUEUE_PATH = root / "work" / "wiki-open-questions.md"

    def tearDown(self):
        for name, value in self._saved.items():
            setattr(wiki, name, value)
        self._temp.cleanup()

    def build(self, pages: list[dict]) -> None:
        """Create a minimal valid fixture vault from page specs.

        Each spec supplies ``rel`` plus optional ``title``, ``type``,
        ``frontmatter`` (extra frontmatter lines) and ``body``. A
        ``wiki/overview.md`` hub is created automatically when absent so
        orphan warnings stay out of the way.
        """
        root = wiki.ROOT
        specs = list(pages)
        if not any(spec["rel"] == "wiki/overview.md" for spec in specs):
            specs.insert(0, {"rel": "wiki/overview.md", "title": "Overview"})
        entries: list[tuple[str, str]] = []
        others = [spec for spec in specs if spec["rel"] != "wiki/overview.md"]
        for spec in specs:
            rel = spec["rel"]
            title = spec.get("title", Path(rel).stem.replace("-", " ").title())
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            frontmatter = [
                "---",
                f"title: {title}",
                f"type: {spec.get('type', 'concept')}",
                "status: current",
                f"created: {DAY}",
                f"updated: {DAY}",
                "tags:",
                "  - wiki",
            ]
            frontmatter.extend(spec.get("frontmatter", []))
            frontmatter.append("---")
            if "body" in spec:
                body = spec["body"]
            elif rel == "wiki/overview.md":
                body = "\n".join(
                    f"- [[{other['rel'][:-3]}|{other.get('title', Path(other['rel']).stem.replace('-', ' ').title())}]]"
                    for other in others
                )
            else:
                body = "See [[wiki/overview|Overview]]."
            path.write_text("\n".join(frontmatter) + "\n\n" + body + "\n", encoding="utf-8")
            entries.append((rel, title))
        index = [
            "---",
            "title: Wiki Index",
            "type: index",
            "status: current",
            f"created: {DAY}",
            f"updated: {DAY}",
            "tags:",
            "  - wiki",
            "---",
            "",
            "# Wiki Index",
            "",
        ]
        index.extend(f"- [[{rel[:-3]}|{title}]]" for rel, title in entries)
        (root / "wiki" / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
        log = ["# System log", ""]
        for rel, title in entries:
            log.extend([f"## [{DAY}] ingest | {title}", "", f"- [[{rel[:-3]}|{title}]] recorded.", ""])
        (root / "log.md").write_text("\n".join(log), encoding="utf-8")

    def lint(self) -> tuple[int, list[str], list[str]]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = wiki.lint()
        output = buffer.getvalue()
        errors = [line[len("ERROR   "):] for line in output.splitlines() if line.startswith("ERROR   ")]
        warnings = [line[len("WARNING "):] for line in output.splitlines() if line.startswith("WARNING ")]
        return code, errors, warnings

    def findings(self, errors: list[str], warnings: list[str], prefix: str) -> list[str]:
        return sorted(
            item for item in errors + warnings if item.startswith(prefix)
        )

    def source_page(self, **overrides) -> dict:
        spec = {
            "rel": "wiki/sources/fixture-source.md",
            "title": "Fixture Source",
            "type": "source",
            "frontmatter": [
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ],
        }
        spec.update(overrides)
        return spec

    def test_vault_relative_source_path_passes(self):
        (wiki.RAW / "processed" / "fixture.md").write_text("source", encoding="utf-8")
        self.build([
            self.source_page(frontmatter=[
                "source_path: raw/processed/fixture.md",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(self.findings(errors, warnings, "wiki/sources/fixture-source.md"), [])

    def test_absolute_source_path_without_marker_is_error(self):
        self.build([
            self.source_page(frontmatter=[
                "source_path: /Users/testuser/projects/fixture",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertIn(
            "wiki/sources/fixture-source.md: source_path is an absolute external path: /Users/testuser/projects/fixture",
            errors,
        )
        self.assertEqual(self.findings(errors, warnings, "wiki/sources/fixture-source.md"), errors)

    def test_declared_external_origin_with_limitation_heading_downgrades_to_warning(self):
        self.build([
            self.source_page(
                frontmatter=[
                    "source_path: /Users/testuser/projects/fixture",
                    "source_archived: external",
                    "source_kind: test fixture",
                    f"ingested: {DAY}",
                ],
                body=(
                    "## Provenance limitation\n\n"
                    "The origin is external and ephemeral; no vault artefact exists.\n"
                ),
            ),
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(
            self.findings(errors, warnings, "wiki/sources/fixture-source.md"),
            [
                "wiki/sources/fixture-source.md: source_path is a declared external origin "
                "(source_archived: external): /Users/testuser/projects/fixture"
            ],
        )

    def test_marker_without_limitation_heading_stays_error(self):
        self.build([
            self.source_page(frontmatter=[
                "source_path: /Users/testuser/projects/fixture",
                "source_archived: external",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
        ])
        code, errors, _ = self.lint()
        self.assertEqual(code, 1)
        self.assertIn(
            "wiki/sources/fixture-source.md: source_path is an absolute external path: /Users/testuser/projects/fixture",
            errors,
        )

    def test_source_path_escaping_the_vault_is_error(self):
        self.build([
            self.source_page(frontmatter=[
                "source_path: ../outside/fixture.md",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
        ])
        code, errors, _ = self.lint()
        self.assertEqual(code, 1)
        self.assertIn(
            "wiki/sources/fixture-source.md: source_path escapes the vault root: ../outside/fixture.md",
            errors,
        )

    def test_markdown_link_to_external_filesystem_is_error(self):
        self.build([
            {
                "rel": "wiki/pages/link-page.md",
                "title": "Link Page",
                "body": (
                    "External [absolute](/Users/testuser/file.md) and "
                    "[file](file:///Users/testuser/file.md) targets, plus "
                    "[local](raw/processed/fixture.md)."
                ),
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertEqual(
            self.findings(errors, warnings, "wiki/pages/link-page.md"),
            [
                "wiki/pages/link-page.md: markdown link target is an external filesystem path: /Users/testuser/file.md",
                "wiki/pages/link-page.md: markdown link target is an external filesystem path: file:///Users/testuser/file.md",
            ],
        )

    def test_bare_external_path_in_prose_warns_but_code_span_does_not(self):
        self.build([
            {
                "rel": "wiki/pages/prose-page.md",
                "title": "Prose Page",
                "body": (
                    "The build ran on /Users/testuser/build-box and read "
                    "`~/Developer/tool` locally, also `/home/testuser/scratch`."
                ),
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(
            self.findings(errors, warnings, "wiki/pages/prose-page.md"),
            ["wiki/pages/prose-page.md: external path pattern in prose: /Users/testuser/build-box"],
        )

    def test_unc_and_file_url_in_prose_warn(self):
        self.build([
            {
                "rel": "wiki/pages/unc-page.md",
                "title": "Unc Page",
                "body": "Copied from \\\\fileserver01\\share\\doc.md via file:///tmp/notes.md.",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(
            self.findings(errors, warnings, "wiki/pages/unc-page.md"),
            [
                "wiki/pages/unc-page.md: external path pattern in prose: \\\\fileserver01\\share\\doc.md",
                "wiki/pages/unc-page.md: external path pattern in prose: file:///tmp/notes.md",
            ],
        )

    def test_nas_mount_points_are_not_flagged_initially(self):
        self.build([
            {
                "rel": "wiki/pages/mount-page.md",
                "title": "Mount Page",
                "body": "Data lives at /mnt/nas/share and /media/testuser/disk for now.",
            },
        ])
        _, errors, warnings = self.lint()
        self.assertEqual(errors, [])
        self.assertEqual(self.findings(errors, warnings, "wiki/pages/mount-page.md"), [])

    def test_history_and_daily_fixtures_are_never_flagged(self):
        self.build([
            {
                "rel": "wiki/sources/fixture-source.md",
                "title": "Fixture Source",
                "type": "source",
                "frontmatter": [
                    "source_path: /Users/testuser/projects/fixture",
                    "source_kind: test fixture",
                    f"ingested: {DAY}",
                ],
            },
        ])
        log = wiki.SYSTEM_LOG.read_text(encoding="utf-8")
        wiki.SYSTEM_LOG.write_text(
            log + "\nHistorical note: ran on /Users/testuser/old-box from \\\\nas01\\share.\n",
            encoding="utf-8",
        )
        (wiki.ROOT / "daily" / f"{DAY}.md").write_text(
            "Worked on /Users/testuser/daily-work and file:///tmp/notes.md.\n",
            encoding="utf-8",
        )
        _, errors, warnings = self.lint()
        self.assertEqual(
            [item for item in errors + warnings if item.startswith(("log.md", "daily/"))],
            [],
        )

    def test_other_path_fields_use_the_same_tiers(self):
        (wiki.RAW / "processed" / "fixture.md").write_text("source", encoding="utf-8")
        self.build([
            {
                "rel": "wiki/pages/field-page.md",
                "title": "Field Page",
                "frontmatter": [
                    "attachment_path: /Volumes/NAS/share/file.md",
                    "export_path: raw/processed/fixture.md",
                ],
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertIn(
            "wiki/pages/field-page.md: attachment_path is an absolute external path: /Volumes/NAS/share/file.md",
            errors,
        )
        self.assertEqual(
            [item for item in errors + warnings if "export_path" in item],
            [],
        )

    def test_findings_identify_the_vault_relative_file(self):
        self.build([
            self.source_page(frontmatter=[
                "source_path: /Users/testuser/projects/fixture",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
            {
                "rel": "wiki/pages/link-page.md",
                "title": "Link Page",
                "body": "[absolute](/Users/testuser/file.md) and /Volumes/NAS/share.md.",
            },
        ])
        _, errors, warnings = self.lint()
        findings = self.findings(errors, warnings, "wiki/")
        self.assertTrue(findings)
        for item in findings:
            self.assertRegex(item, FINDING_FILE_RE)

    def test_markdown_link_titles_and_angle_brackets_reach_the_error_tier(self):
        self.build([
            {
                "rel": "wiki/pages/titled-page.md",
                "title": "Titled Page",
                "body": (
                    "[titled](/Users/testuser/file.md \"Source\") and "
                    "[spaced](</Users/testuser/My File.md>)."
                ),
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertCountEqual(
            self.findings(errors, warnings, "wiki/pages/titled-page.md"),
            [
                "wiki/pages/titled-page.md: markdown link target is an external filesystem path: /Users/testuser/file.md",
                "wiki/pages/titled-page.md: markdown link target is an external filesystem path: /Users/testuser/My File.md",
            ],
        )

    def test_symlinked_source_path_resolving_outside_vault_is_error(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "external-source.md"
            target.write_text("external", encoding="utf-8")
            (wiki.RAW / "processed" / "linked.md").symlink_to(target)
            self.build([
                self.source_page(frontmatter=[
                    "source_path: raw/processed/linked.md",
                    "source_kind: test fixture",
                    f"ingested: {DAY}",
                ]),
            ])
            code, errors, warnings = self.lint()
            self.assertEqual(code, 1)
            self.assertIn(
                "wiki/sources/fixture-source.md: source_path resolves outside the vault root: raw/processed/linked.md",
                errors,
            )

    def test_symlinked_source_path_inside_vault_passes(self):
        (wiki.RAW / "processed" / "fixture.md").write_text("source", encoding="utf-8")
        (wiki.RAW / "processed" / "linked.md").symlink_to(wiki.RAW / "processed" / "fixture.md")
        self.build([
            self.source_page(frontmatter=[
                "source_path: raw/processed/linked.md",
                "source_kind: test fixture",
                f"ingested: {DAY}",
            ]),
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(self.findings(errors, warnings, "wiki/sources/fixture-source.md"), [])

    def test_markdown_link_inside_inline_code_is_exempt(self):
        self.build([
            {
                "rel": "wiki/pages/code-page.md",
                "title": "Code Page",
                "body": "Documented example: `[example](/home/testuser/file.md)` stays prose.",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(self.findings(errors, warnings, "wiki/pages/code-page.md"), [])

    def test_markdown_link_outside_inline_code_is_still_an_error(self):
        self.build([
            {
                "rel": "wiki/pages/mixed-code-page.md",
                "title": "Mixed Code Page",
                "body": "Example `[example](/home/testuser/doc.md)` and live [real](/home/testuser/file.md).",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertCountEqual(
            self.findings(errors, warnings, "wiki/pages/mixed-code-page.md"),
            ["wiki/pages/mixed-code-page.md: markdown link target is an external filesystem path: /home/testuser/file.md"],
        )

    def test_web_url_links_are_exempt_from_the_filesystem_boundary(self):
        self.build([
            {
                "rel": "wiki/pages/web-page.md",
                "title": "Web Page",
                "body": "See [the study](https://example.org/home/alice/report) and [other](http://example.com/Users/bob).",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(self.findings(errors, warnings, "wiki/pages/web-page.md"), [])

    def test_web_urls_in_prose_are_not_flagged(self):
        self.build([
            {
                "rel": "wiki/pages/prose-web-page.md",
                "title": "Prose Web Page",
                "body": "The data lives at https://example.org/home/alice and the paper is at http://example.com/~bob/notes.",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(self.findings(errors, warnings, "wiki/pages/prose-web-page.md"), [])

    def test_drive_letter_and_escaping_link_targets_are_errors(self):
        self.build([
            {
                "rel": "wiki/pages/escape-page.md",
                "title": "Escape Page",
                "body": "Windows [notes](C:/notes.md) and [outside](../../../outside.md).",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 1)
        self.assertCountEqual(
            self.findings(errors, warnings, "wiki/pages/escape-page.md"),
            [
                "wiki/pages/escape-page.md: markdown link target is an external filesystem path: C:/notes.md",
                "wiki/pages/escape-page.md: markdown link target escapes the vault root: ../../../outside.md",
            ],
        )

    def test_page_relative_link_inside_vault_is_not_flagged(self):
        self.build([
            {
                "rel": "wiki/pages/nested-page.md",
                "title": "Nested Page",
                "body": "[Open raw source](<../../raw/processed/Global Accounts.%7C Community.pdf>) stays inside the vault.",
            },
        ])
        code, errors, warnings = self.lint()
        self.assertEqual(code, 0)
        self.assertEqual(self.findings(errors, warnings, "wiki/pages/nested-page.md"), [])


if __name__ == "__main__":
    unittest.main()