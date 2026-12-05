# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import io
import json
import os
import re
import subprocess
import sys
from unittest import mock

from support import ROOT, IsolatedTestCase, subprocess_env

from agiw_mcp import __main__ as cli
from agiw_mcp import __version__, consent, readiness, tools


class CliTests(IsolatedTestCase):
    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "agiw_mcp", *args],
            input=b"",
            capture_output=True,
            cwd=str(ROOT),
            env=subprocess_env(self.config_dir),
            timeout=10,
        )

    def test_version(self):
        done = self.invoke("--version")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout.decode().strip(), rf"^agiw-mcp {re.escape(__version__)}(?: \([0-9a-f]{{7}}\))?$")
        self.assertEqual(done.stderr, b"")

    def test_version_includes_revision_when_git_metadata_is_available(self):
        with mock.patch.object(cli, "git_revision", return_value="a1b2c3d"):
            with mock.patch("sys.stdout", new_callable=io.StringIO) as output:
                self.assertEqual(cli.main(["--version"]), 0)
            self.assertEqual(output.getvalue().strip(), f"agiw-mcp {__version__} (a1b2c3d)")

    def test_version_omits_revision_when_git_metadata_is_unavailable(self):
        with mock.patch.object(cli, "git_revision", return_value=None):
            with mock.patch("sys.stdout", new_callable=io.StringIO) as output:
                self.assertEqual(cli.main(["--version"]), 0)
            self.assertEqual(output.getvalue().strip(), f"agiw-mcp {__version__}")

    def test_git_revision_requires_tracked_package_files(self):
        with mock.patch.object(cli.subprocess, "run") as run:
            run.side_effect = [
                subprocess.CompletedProcess([], 0, str(ROOT) + "\n", ""),
                subprocess.CompletedProcess([], 0, "other_package/__init__.py\n", ""),
            ]
            self.assertIsNone(cli.git_revision())
        self.assertEqual(run.call_count, 2)

    def test_git_revision_accepts_package_at_repository_root(self):
        with mock.patch.object(cli, "__file__", str(ROOT / "__main__.py")):
            with mock.patch.object(cli.subprocess, "run") as run:
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, str(ROOT) + "\n", ""),
                    subprocess.CompletedProcess([], 0, "__init__.py\n", ""),
                    subprocess.CompletedProcess([], 0, "a1b2c3d\n", ""),
                ]
                self.assertEqual(cli.git_revision(), "a1b2c3d")

    def test_version_matches_pyproject_and_the_cli(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'(?m)^version\s*=\s*"([^"]+)"\s*$', text)
        self.assertIsNotNone(match)
        declared = match.group(1)
        self.assertEqual(declared, __version__)
        done = self.invoke("--version")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout.decode().strip(), rf"^agiw-mcp {re.escape(declared)}(?: \([0-9a-f]{{7}}\))?$")

    def test_readiness_exit_codes(self):
        for status, expected in (("READY", 0), ("NOT_READY", 1)):
            with (
                self.subTest(status=status),
                mock.patch.object(readiness, "evaluate", return_value={"status": status}) as probe,
                mock.patch("sys.stdout", new_callable=io.StringIO) as output,
            ):
                code = cli.main(["readiness"])
                self.assertEqual(code, expected)
                self.assertEqual(json.loads(output.getvalue()), {"status": status})
                probe.assert_called_once_with(stop_at_first=True)

    def test_help_prints_to_stdout_and_exits_zero(self):
        for args in (("--help",), ("-h",), ("help",)):
            with self.subTest(args=args):
                done = self.invoke(*args)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stderr, b"")
                text = done.stdout.decode()
                for word in (
                    "readiness",
                    "--all",
                    "status",
                    "consent",
                    "--version",
                    "AGIW_MCP_CONFIG_DIR",
                    "AGIW_MCP_BASE_URL",
                ):
                    self.assertIn(word, text)
                self.assertIn(str(self.config_dir), text)

    def test_help_with_extra_arguments_is_refused(self):
        done = self.invoke("--help", "extra")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, b"")

    def test_readiness_all_reports_every_check(self):
        with (
            mock.patch.object(readiness, "evaluate", return_value={"status": "NOT_READY"}) as probe,
            mock.patch("sys.stdout", new_callable=io.StringIO),
        ):
            self.assertEqual(cli.main(["readiness", "--all"]), 1)
        probe.assert_called_once_with(stop_at_first=False)

    def test_readiness_all_subprocess_lists_more_than_the_first_failure(self):
        plain = json.loads(self.invoke("readiness").stdout)
        full = json.loads(self.invoke("readiness", "--all").stdout)
        self.assertEqual(full["status"], plain["status"])
        self.assertGreater(len(full["checks"]), len(plain["checks"]))

    def test_readiness_unknown_flag_is_refused(self):
        done = self.invoke("readiness", "--bogus")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, b"")

    def test_status(self):
        with (
            mock.patch.object(tools, "status_tool", return_value={"config": None, "configError": "broken"}) as status,
            mock.patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            self.assertEqual(cli.main(["status"]), 0)
        status.assert_called_once_with({})
        self.assertEqual(json.loads(output.getvalue()), {"config": None, "configError": "broken"})

    def test_consent_show_and_revoke(self):
        self.grant_consent()
        shown = self.invoke("consent", "show")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        # Windows text-mode stdout writes CRLF. The disclosure itself is LF.
        self.assertIn(consent.disclosure_text(), shown.stdout.decode().replace("\r\n", "\n"))
        self.assertIn("Consent recorded: yes", shown.stdout.decode())
        revoked = self.invoke("consent", "revoke")
        self.assertEqual(revoked.returncode, 0, revoked.stderr)
        self.assertFalse(json.loads(revoked.stdout)["granted"])
        self.assertFalse(consent.consent_recorded())
        self.assertIn(b"Consent recorded: no", self.invoke("consent", "show").stdout)

    def test_consent_show_and_revoke_report_tool_errors_without_tracebacks(self):
        with (
            mock.patch.dict(os.environ, {"AGIW_MCP_CONFIG_DIR": "relative"}),
            mock.patch("sys.stderr", new_callable=io.StringIO) as errors,
        ):
            for action in ("show", "revoke"):
                errors.seek(0)
                errors.truncate(0)
                self.assertEqual(cli.main(["consent", action]), 1)
                self.assertIn("absolute", errors.getvalue())
                self.assertNotIn("Traceback", errors.getvalue())

    def test_non_tty_grant_is_refused(self):
        done = self.invoke("consent", "grant")
        self.assertEqual(done.returncode, 2)
        self.assertIn(b"interactive terminal", done.stderr)
        self.assertFalse(consent.consent_recorded())

    def test_unknown_subcommand_prints_usage(self):
        for args in (("unknown",), ("consent", "unknown"), ("status", "extra")):
            with self.subTest(args=args):
                done = self.invoke(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn(cli.USAGE, done.stderr.decode())
                self.assertEqual(done.stdout, b"")
