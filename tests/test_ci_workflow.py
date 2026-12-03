# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import re
import unittest

from support import ROOT


class WorkflowTests(unittest.TestCase):
    def test_self_hosted_runners_are_gated_to_upstream_repository(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        test_job = re.search(r"(?ms)^  test:.*?(?=^  python-only:)", workflow).group()
        windows_job = re.search(r"(?ms)^  windows:.*?(?=^  suite-compat:)", workflow).group()
        guard = "github.repository == 'louiscalata/agiw-mcp'"
        self.assertIn(guard, test_job)
        self.assertIn(guard, windows_job)
