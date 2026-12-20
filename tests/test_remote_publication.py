"""Exercise remote-publication boundaries without touching a real checkout."""

import importlib.util
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools" if (ROOT / "tools" / "publish_framework.py").is_file() else ROOT / "framework" / "tools"
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("publisher_remote_test", TOOLS / "publish_framework.py")
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class RemotePublicationTests(unittest.TestCase):
    @unittest.skipIf((ROOT / "framework").is_dir(), "export requires the canonical vault layout")
    def test_validation_does_not_change_staged_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            fingerprint = publisher.export_framework(stage)
            publisher.validate_export(stage)
            self.assertEqual(publisher.tree_digest(stage), fingerprint)

    def test_fingerprint_mismatch_fails_before_checkout_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            stage.mkdir()
            (stage / "example").write_text("synthetic")
            with patch.object(publisher, "assert_target") as target_check:
                with self.assertRaisesRegex(publisher.PublishError, "fingerprint"):
                    publisher.publish_staged(Path(temporary) / "checkout", stage, "wrong", "owner/repo", "user", "main")
                target_check.assert_not_called()

    def test_ignored_files_block_before_fetch(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            stage.mkdir()
            (stage / "example").write_text("synthetic")
            digest = publisher.tree_digest(stage)
            with patch.object(publisher, "assert_target"), patch.object(
                publisher, "git", return_value=SimpleNamespace(stdout="!! private-file\n")
            ) as git:
                with self.assertRaisesRegex(publisher.PublishError, "ignored files"):
                    publisher.publish_staged(Path(temporary) / "checkout", stage, digest, "owner/repo", "user", "main")
                git.assert_called_once()

    def test_receiver_rejects_archive_traversal(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            entry = tarfile.TarInfo("../escape")
            entry.size = 1
            tar.addfile(entry, io.BytesIO(b"x"))
        result = subprocess.run(
            [sys.executable, "-c", publisher.REMOTE_RECEIVER, "/nonexistent", "wrong", "owner/repo", "user", "main"],
            input=archive.getvalue(), capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Unsafe export archive member", result.stderr)


if __name__ == "__main__":
    unittest.main()
