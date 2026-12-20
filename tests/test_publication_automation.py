"""Check the publication definition without running the publisher."""

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework" if (ROOT / "framework").is_dir() else ROOT


class PublicationAutomationTests(unittest.TestCase):
    def test_definition_uses_direct_publisher_command(self):
        path = FRAMEWORK / "automation-definitions" / "framework-weekly-publication.json"
        definition = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(definition["schedule"], "03:00 every Sunday in the user's local timezone")
        self.assertEqual(definition["workspace"], "{{VAULT_PATH}}")
        self.assertEqual(definition["command"], [
            "python3", "tools/publish_framework.py",
            "--target", "{{PUBLIC_REPO_PATH}}",
            "--repo", "{{GITHUB_OWNER}}/secondbrain-framework",
            "--assignee", "{{GITHUB_LOGIN}}",
            "--ssh-host", "{{PUBLICATION_SSH_HOST}}",
        ])
        self.assertNotIn("prompt", definition)


if __name__ == "__main__":
    unittest.main()
