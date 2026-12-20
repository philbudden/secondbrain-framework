"""Check the portable rollover definition without running the automation."""

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework" if (ROOT / "framework").is_dir() else ROOT


class RolloverAutomationTests(unittest.TestCase):
    def test_definition_uses_mechanical_guarded_rollover(self):
        path = FRAMEWORK / "automation-definitions" / "dtm-daily-rollover.json"
        definition = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(definition["role"], "Digital TeamMate")
        self.assertEqual(definition["schedule"], "00:01 daily in the user's local timezone")
        self.assertEqual(definition["workspace"], "{{VAULT_PATH}}")
        self.assertEqual(definition["command"], ["python3", "tools/dtm.py", "rollover"])
        self.assertNotIn("prompt", definition)


if __name__ == "__main__":
    unittest.main()
