# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from support import ROOT, IsolatedTestCase, write_fake_node

from agiw_mcp import nisi


class NisiRunErrorTests(IsolatedTestCase):
    def test_the_python_syntax_checker_reports_on_a_stdout_that_cannot_encode_the_error(self):
        runner = (ROOT / "src" / "agiw_mcp" / "nisi_runner.mjs").read_text(encoding="utf-8")
        block = re.search(r"const PYTHON_CHECK = \[(.*?)\]\.join\('\\n'\);", runner, re.S).group(1)
        checker = "\n".join(re.findall(r"'([^']*)'", block))
        narrow = "import sys\nsys.stdout.reconfigure(encoding='ascii', errors='strict')\n" + checker

        done = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", narrow],
            input="x = \U0001f600\n".encode("utf-8"),
            capture_output=True,
            timeout=20,
        )

        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn(b"line 1", done.stdout)

    @unittest.skipIf(os.name != "posix", "fake runners use Python shebangs")
    def test_permission_flags_are_read_again_after_node_is_replaced(self):
        nisi._FLAG_CACHE.clear()
        node = write_fake_node(self.tmp / "bin", "print('--permission')\n")
        self.assertEqual(nisi.permission_base(str(node)), ["--permission"])

        newer = write_fake_node(self.tmp / "newer", "print('--permission --allow-net')\n")
        os.replace(newer, node)

        self.assertEqual(nisi.permission_base(str(node)), ["--permission", "--allow-net"])

    def test_a_failed_copy_of_the_bundle_is_reported_as_unreadable(self):
        with mock.patch.object(nisi, "_write_new", side_effect=OSError("disk full")):
            with self.assertRaises(nisi.NisiError) as caught:
                nisi._copy_verified(nisi.VENDOR_DIR, self.tmp / "copy")

        self.assertEqual(caught.exception.code, "NISI_UNREADABLE")

    def test_windows_kills_the_whole_process_tree(self):
        taskkill = os.path.join("D:\\Windows", "System32", "taskkill.exe")
        for failure in (None, subprocess.TimeoutExpired("taskkill", 5), FileNotFoundError("taskkill")):
            with self.subTest(failure=failure):
                proc = mock.Mock(pid=4242)
                with (
                    mock.patch.object(nisi.os, "name", "nt"),
                    mock.patch.dict(nisi.os.environ, {"SystemRoot": "D:\\Windows"}),
                    mock.patch.object(nisi.subprocess, "run", side_effect=failure) as run,
                ):
                    nisi._kill_tree(proc)

                self.assertEqual(run.call_args.args[0], [taskkill, "/F", "/T", "/PID", "4242"])
                proc.kill.assert_called_once_with()
