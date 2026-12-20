"""Regression tests for document and deck browser and image handling."""

import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if not TOOLS.exists():
    TOOLS = ROOT / "framework" / "tools"
sys.path.insert(0, str(TOOLS))
import decks
import document_deliverables as deliverables


def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


class DeliverableTests(unittest.TestCase):
    def test_png_stamp_and_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.png"
            ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            path.write_bytes(b"\x89PNG\r\n\x1a\n" + ihdr + chunk(b"pHYs", b"\0" * 9) + chunk(b"IEND", b""))
            deliverables.stamp_png_dpi(path, 2)
            data = path.read_bytes()
            offset = 8 + len(ihdr)
            self.assertEqual(struct.unpack_from(">I", data, offset)[0], 9)
            self.assertEqual(data[offset + 4:offset + 8], b"pHYs")
            payload = data[offset + 8:offset + 17]
            self.assertEqual(struct.unpack(">IIB", payload), (5669, 5669, 1))
            self.assertEqual(struct.unpack_from(">I", data, offset + 17)[0], zlib.crc32(b"pHYs" + payload))
            self.assertEqual(data.count(b"pHYs"), 1)
            path.write_bytes(b"not a png")
            deliverables.stamp_png_dpi(path, 2)
            self.assertEqual(path.read_bytes(), b"not a png")

    def test_mermaid_browser_precedence_and_fallback(self):
        with mock.patch.object(Path, "glob", return_value=[]), mock.patch.object(deliverables, "executable") as usable:
            with mock.patch.dict(os.environ, {"CHROME_PATH": "/custom/browser"}):
                usable.side_effect = lambda p: str(p) in ("/custom/browser", "/usr/bin/chromium")
                self.assertEqual(deliverables.mermaid_browser(), Path("/custom/browser"))
                usable.side_effect = lambda p: str(p) == "/usr/bin/chromium"
                self.assertEqual(deliverables.mermaid_browser(), Path("/usr/bin/chromium"))
                usable.return_value = False
                usable.side_effect = None
                self.assertIsNone(deliverables.mermaid_browser())

    def test_mermaid_mac_cached_browser(self):
        cached = Path("/fake/mac/browser")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(Path, "glob", return_value=[cached]), mock.patch.object(deliverables, "executable", side_effect=lambda p: p == cached):
            self.assertEqual(deliverables.mermaid_browser(), cached)

    def test_deck_shim_and_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shim, chrome, other = (root / name for name in ("shim", "chrome", "other"))
            for path in (shim, other):
                path.write_text("#!/bin/sh\n")
                path.chmod(0o755)
            with mock.patch.object(decks, "MARP_SHIM", shim), mock.patch.object(decks, "MAC_CHROME", chrome), mock.patch.object(decks, "DEFAULT_CHROME_CANDIDATES", [shim]):
                with mock.patch.dict(os.environ, {}, clear=True):
                    self.assertIsNone(decks.default_chrome_path())
                    chrome.write_text("#!/bin/sh\n")
                    chrome.chmod(0o755)
                    self.assertEqual(decks.default_chrome_path(), str(shim))
                with mock.patch.dict(os.environ, {"CHROME_PATH": str(other)}):
                    self.assertEqual(decks.default_chrome_path(), str(other))
                chrome.chmod(0o644)
                self.assertFalse(decks.usable_browser(shim))

    def test_font_override_and_detection(self):
        with mock.patch.dict(os.environ, {"SECOND_BRAIN_MAINFONT": "Custom"}):
            self.assertEqual(deliverables.main_font(), "Custom")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(deliverables.subprocess, "run") as run:
            run.return_value.stdout = "Other\nLiberation Sans\n"
            self.assertEqual(deliverables.main_font(), "Liberation Sans")

    @unittest.skipUnless(all(shutil.which(tool) for tool in ("pandoc", "typst", "mmdc")) and deliverables.mermaid_browser(), "PDF toolchain or browser unavailable")
    def test_pdf_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source.md", root / "result.pdf"
            source.write_text("# Synthetic\n\n```mermaid\nflowchart LR\n A --> B\n```\n")
            deliverables.build_pdf(source, output, [])
            self.assertTrue(output.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
