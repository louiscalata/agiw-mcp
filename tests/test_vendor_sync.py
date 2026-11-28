# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Check the vendored Nisi tree from a source checkout."""

from __future__ import annotations

import subprocess
import sys
import unittest

from support import ROOT

from agiw_mcp import nisi


class VendorSyncTests(unittest.TestCase):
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
