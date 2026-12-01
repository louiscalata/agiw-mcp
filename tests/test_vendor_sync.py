# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Check the vendored Nisi tree from a source checkout."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

from agiw_mcp import nisi


class VendorSyncTests(unittest.TestCase):
    def test_changed_file_is_rejected_without_touching_the_committed_tree(self):
        source = ROOT / "src/agiw_mcp/vendor/nisi"
        original = (source / "package/index.mjs").read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "nisi"
            shutil.copytree(source, destination)
            changed = destination / "package/index.mjs"
            changed.write_bytes(changed.read_bytes() + b"\n")
            result = subprocess.run(
                [sys.executable, "-B", "scripts/vendor-sync.py", "check", "--dest", str(destination)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("File hash mismatch", result.stderr)
        self.assertEqual((source / "package/index.mjs").read_bytes(), original)

    def test_committed_tree_matches_manifest(self):
        result = subprocess.run(
            [sys.executable, "-B", "scripts/vendor-sync.py", "check", "--dest", "src/agiw_mcp/vendor/nisi"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        nisi.verify_vendor()
