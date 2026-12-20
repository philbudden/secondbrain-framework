"""Check the portable OpenCode profiles without invoking a model or touching notes."""

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework" if (ROOT / "framework").is_dir() else ROOT
OPENCODE = FRAMEWORK / "opencode" if FRAMEWORK != ROOT else ROOT / ".opencode"

ROLE_CONTRACTS = {
    "dtm": "DTM.md",
    "knowledge": "roles/knowledge.md",
    "coding": "roles/coding.md",
    "writing": "roles/writing.md",
    "research": "roles/research.md",
    "documents": "roles/documents.md",
}


@unittest.skipUnless(OPENCODE.is_dir(), "run in an installed vault")
class OpenCodeIntegrationTests(unittest.TestCase):
    def installed_roles(self) -> dict[str, str]:
        return {name: contract for name, contract in ROLE_CONTRACTS.items() if (FRAMEWORK / contract).is_file()}

    def test_installed_roles_have_profiles_and_config(self):
        config = json.loads((OPENCODE / "opencode.json").read_text())
        installed = self.installed_roles()
        self.assertIn("dtm", installed)
        self.assertIn("knowledge", installed)
        for name, contract in installed.items():
            with self.subTest(role=name):
                profile = (OPENCODE / "agents" / f"{name}.md").read_text()
                self.assertIn("mode: primary", profile)
                self.assertIn("AGENTS.md", profile)
                self.assertIn(contract, profile)
                self.assertTrue((FRAMEWORK / contract).is_file())
                self.assertIn(
                    {"action": "shell", "resource": "*", "effect": "ask"},
                    config["agents"][name]["permissions"],
                )

    def test_no_dangling_profiles_or_missing_profiles(self):
        config = json.loads((OPENCODE / "opencode.json").read_text())
        for profile in sorted((OPENCODE / "agents").glob("*.md")):
            name = profile.stem
            self.assertIn(name, ROLE_CONTRACTS, f"dangling agent profile {profile.name}")
            self.assertTrue((FRAMEWORK / ROLE_CONTRACTS[name]).is_file(), f"profile without contract: {profile.name}")
            self.assertIn(name, config["agents"], f"profile without config entry: {profile.name}")
        for name in self.installed_roles():
            self.assertTrue((OPENCODE / "agents" / f"{name}.md").is_file(), f"installed role without profile: {name}")

    def test_daily_edit_policy_and_shell_approvals(self):
        config = json.loads((OPENCODE / "opencode.json").read_text())
        policies = config["policies"]
        for resource in ("edit:daily/*", "edit:*/daily/*"):
            self.assertIn({"action": "tool.use", "resource": resource, "effect": "deny"}, policies)
        for role in self.installed_roles():
            self.assertIn(
                {"action": "shell", "resource": "*", "effect": "ask"},
                config["agents"][role]["permissions"],
            )
        self.assertIn("./skills", config["skills"])


if __name__ == "__main__":
    unittest.main()