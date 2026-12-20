"""Check the portable Coding contract and private environment boundary."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework" if (ROOT / "framework").is_dir() else ROOT
sys.path.insert(0, str(FRAMEWORK / "tools"))
import export_framework


class CodingEnvironmentTests(unittest.TestCase):
    def test_guidance_is_optional_and_loaded_on_demand(self):
        contract = (FRAMEWORK / "roles" / "coding.md").read_text(encoding="utf-8")
        self.assertIn("`environment/coding.md` if it exists", contract)
        self.assertIn("load it on demand, not at role startup", contract)
        self.assertIn("host-only operations and their tests", contract)

    def test_private_environment_is_denied_even_if_allowlisted(self):
        manifest_path = (FRAMEWORK / "publication-manifest.json" if FRAMEWORK != ROOT
                         else ROOT / "publication" / "manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertIn("environment", manifest["forbidden_live_prefixes"])
        self.assertFalse(any(entry["source"] == "environment" or
                             entry["source"].startswith("environment/")
                             for entry in manifest["entries"]))

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "vault"
            (root / "environment").mkdir(parents=True)
            (root / "environment" / "coding.md").write_text("private", encoding="utf-8")
            manifest["entries"] = [{"source": "environment/coding.md", "destination": "leak.md"}]
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(export_framework, "LIVE_ROOT", root), patch.object(export_framework, "MANIFEST", path):
                with self.assertRaisesRegex(export_framework.ExportError, "denied source"):
                    export_framework.export_framework(Path(temporary) / "output")


if __name__ == "__main__":
    unittest.main()
