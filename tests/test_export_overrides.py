"""Publication manifest override behaviour: neutral shipped content replaces
the live file for allowlisted entries, fail closed on malformed overrides."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework" if (ROOT / "framework").is_dir() else ROOT


def load_export_module():
    path = FRAMEWORK / "tools" / "export_framework.py"
    spec = importlib.util.spec_from_file_location("secondbrain_export", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExportOverrideTests(unittest.TestCase):
    def setUp(self):
        self.module = load_export_module()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.live = root / "live"
        self.output = root / "out"
        (self.live / ".obsidian").mkdir(parents=True)
        (self.live / "publication").mkdir()
        (self.live / ".obsidian" / "app.json").write_text(
            json.dumps({"vimMode": True, "folderConvention": "raw"}), encoding="utf-8"
        )
        self.module.LIVE_ROOT = self.live
        self.module.MANIFEST = self.live / "publication" / "manifest.json"
        self.write_manifest(
            [
                {
                    "source": ".obsidian/app.json",
                    "destination": "framework/obsidian/app.json",
                    "override": {"folderConvention": "raw"},
                }
            ]
        )

    def write_manifest(self, entries):
        (self.live / "publication" / "manifest.json").write_text(
            json.dumps({"version": 1, "entries": entries}), encoding="utf-8"
        )

    def test_override_replaces_live_content(self):
        self.module.export_framework(self.output)
        shipped = json.loads((self.output / "framework" / "obsidian" / "app.json").read_text(encoding="utf-8"))
        self.assertEqual(shipped, {"folderConvention": "raw"})

    def test_override_on_directory_source_fails(self):
        self.write_manifest(
            [{"source": ".obsidian", "destination": "framework/obsidian", "override": {"a": 1}}]
        )
        with self.assertRaises(self.module.ExportError):
            self.module.export_framework(self.output)

    def test_unknown_entry_key_fails(self):
        self.write_manifest(
            [{"source": ".obsidian/app.json", "destination": "x.json", "extra": 1}]
        )
        with self.assertRaises(self.module.ExportError):
            self.module.export_framework(self.output)

    def test_override_must_be_an_object(self):
        self.write_manifest(
            [{"source": ".obsidian/app.json", "destination": "x.json", "override": ["a"]}]
        )
        with self.assertRaises(self.module.ExportError):
            self.module.export_framework(self.output)


class ShippedManifestNeutralTests(unittest.TestCase):
    """The declared seed is pinned to exactly the intended convention keys, and
    the shipped file must match it: a stale or accidentally expanded seed
    cannot pass while differing from the declared neutral defaults."""

    INTENDED_APP_SEED = {
        "promptDelete": False,
        "alwaysUpdateLinks": True,
        "newFileLocation": "folder",
        "newFileFolderPath": "raw",
        "attachmentFolderPath": "raw/assets",
    }

    def app_json_entry(self):
        manifest_path = (FRAMEWORK / "publication-manifest.json" if FRAMEWORK != ROOT
                         else ROOT / "publication" / "manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return next(
            item for item in manifest["entries"] if item.get("source") == ".obsidian/app.json"
        )

    def test_override_declares_exactly_the_intended_neutral_seed(self):
        entry = self.app_json_entry()
        self.assertIn("override", entry)
        self.assertEqual(entry["override"], self.INTENDED_APP_SEED)

    def test_shipped_app_json_matches_the_declared_override(self):
        entry = self.app_json_entry()
        if FRAMEWORK != ROOT:
            shipped = FRAMEWORK / "obsidian" / "app.json"
        else:
            # Vault layout: no shipped tree exists here, so generate one with
            # the export and compare the seed it produces.
            module = load_export_module()
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            module.export_framework(Path(temporary.name))
            shipped = Path(temporary.name) / "framework" / "obsidian" / "app.json"
        self.assertEqual(json.loads(shipped.read_text(encoding="utf-8")), entry["override"])


if __name__ == "__main__":
    unittest.main()