# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
import unittest

from support import ROOT


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / ".github" / "workflows" / "ci.yml"
        if not path.is_file():
            self.skipTest(".github/workflows/ci.yml is not in an sdist")
        self.workflow = path.read_text(encoding="utf-8")

    def test_push_trigger_is_limited_to_main(self):
        triggers = re.search(r"(?m)^on:\n((?:  [^\n]*\n)+)", self.workflow)
        self.assertIsNotNone(triggers)
        self.assertEqual(triggers[1], "  push:\n    branches: [main]\n  pull_request:\n")

    def test_every_runner_selector_is_hosted_or_gated_to_upstream_main_pushes(self):
        hosted = {"ubuntu-latest", "macos-latest", "windows-latest"}
        # Match the entire selector so an alternate route to the self-hosted labels fails the test.
        upstream_main_push = (
            r"\$\{\{ github\.repository == 'louiscalata/agiw-mcp' && "
            r"github\.event_name == 'push' && github\.ref == 'refs/heads/main' && "
            r"(?:matrix\.os == 'macos-latest' && )?"
            r"""fromJSON\('\["self-hosted", ?"[^"]+"\]'\) \|\| (matrix\.os|'[^']+') \}\}"""
        )
        _, jobs = self.workflow.split("\njobs:\n", 1)
        preamble, *entries = re.split(r"(?m)^  ([^\s#][^\n]*)$", jobs)
        self.assertEqual(preamble.strip(), "")
        self.assertTrue(entries)
        for header, job in zip(entries[::2], entries[1::2], strict=True):
            with self.subTest(job=header):
                self.assertRegex(header, r"\A[\w-]+:\Z")
                selectors = re.findall(r"(?m)^    runs-on: ([^\n]+)((?:\n      [^\n]+)*)", job)
                self.assertEqual(len(selectors), 1)
                first, continuation = selectors[0]
                selector = " ".join(continuation.split()) if first == ">-" else first
                if selector in hosted:
                    continue
                match = re.fullmatch(upstream_main_push, selector)
                self.assertIsNotNone(match, selector)
                fallback = match[1]
                if fallback == "matrix.os":
                    matrix = re.search(r"(?m)^      matrix:\n((?:        [^\n]*\n)+)", job)
                    self.assertIsNotNone(matrix)
                    # Accept only the matrix layout used here so inline or dynamic runner labels cannot slip by.
                    layout = (
                        r"        os: \[([\w, -]+)\]\n"
                        r'        python: \["[\d.]+"(?:, "[\d.]+")*\]\n'
                        r'        node: \["\d+"(?:, "\d+")*\]\n'
                        r"(?:        include:\n(?:          - os: ([\w-]+)\n"
                        r'            python: "[\d.]+"\n            node: "\d+"\n)+)?'
                    )
                    self.assertRegex(matrix[1], r"\A" + layout + r"\Z")
                    for value in re.findall(r"os: (.+)", matrix[1]):
                        self.assertLessEqual(set(value.strip("[]").split(", ")), hosted)
                else:
                    self.assertIn(fallback.strip("'"), hosted)
