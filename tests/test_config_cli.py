# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import sys
import unittest

from support import ROOT, IsolatedTestCase, subprocess_env

from agiw_mcp.config import display_path


class ConfigCliTests(IsolatedTestCase):
    def invoke(self, *args, extra_env=None):
        env = subprocess_env(self.config_dir)
        env.update(extra_env or {})
        return subprocess.run(
            [sys.executable, "-B", "-m", "agiw_mcp", "config", *args],
            input=b"",
            capture_output=True,
            cwd=str(ROOT),
            env=env,
            timeout=10,
        )

    @property
    def config_file(self):
        return self.config_dir / "config.json"

    def read_file(self):
        return json.loads(self.config_file.read_text(encoding="utf-8"))

    def seed_file(self, value):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(json.dumps(value), encoding="utf-8")

    def test_path(self):
        done = self.invoke("path")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.decode().strip(), display_path(self.config_file))
        self.assertEqual(done.stderr, b"")

    def test_path_reports_invalid_config_directory(self):
        done = self.invoke("path", extra_env={"AGIW_MCP_CONFIG_DIR": "relative/dir"})
        self.assert_invalid_config_directory(done)

    def test_show_reports_invalid_config_directory(self):
        done = self.invoke("show", extra_env={"AGIW_MCP_CONFIG_DIR": "relative/dir"})
        self.assert_invalid_config_directory(done)

    def test_set_reports_invalid_config_directory(self):
        done = self.invoke("set", "author_model", "x", extra_env={"AGIW_MCP_CONFIG_DIR": "relative/dir"})
        self.assert_invalid_config_directory(done)

    def assert_invalid_config_directory(self, done):
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, b"")
        self.assertIn(b"AGIW_MCP_CONFIG_DIR must be an absolute path.", done.stderr)
        self.assertNotIn(b"Traceback", done.stderr)

    def test_show_includes_effective_environment_config(self):
        done = self.invoke(
            "show", extra_env={"AGIW_MCP_AUTHOR_MODEL": "env-author", "AGIW_MCP_REVIEWER_MODEL": "env-reviewer"}
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        shown = json.loads(done.stdout)
        self.assertEqual(shown["author_model"], "env-author")
        self.assertEqual(shown["reviewer_model"], "env-reviewer")
        self.assertEqual(done.stderr, b"")

    def test_show_reports_config_error(self):
        self.config_dir.mkdir(parents=True)
        self.config_file.write_text("not json", encoding="utf-8")
        done = self.invoke("show")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, b"")
        self.assertIn(b"not valid JSON", done.stderr)

    def test_set_round_trips_each_editable_key(self):
        cases = (
            ("author_model", "writer-new"),
            ("reviewer_model", "reader-new"),
            ("model_base_url", "http://127.0.0.1:4321/v1"),
            ("reviewer_base_url", "http://[::1]:4322/v1"),
        )
        for key, value in cases:
            with self.subTest(key=key):
                done = self.invoke("set", key, value)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.read_file()[key], value)
                output = done.stdout.decode()
                self.assertIn(display_path(self.config_file), output)
                self.assertIn(key, output)
                self.assertNotIn(value, output)

    @unittest.skipUnless(os.name == "posix", "POSIX file mode")
    def test_set_creates_private_file(self):
        done = self.invoke("set", "author_model", "writer")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.config_file.stat().st_mode & 0o777, 0o600)

    def test_refuses_known_manual_keys_without_changing_file(self):
        original = {"model_base_url": "http://127.0.0.1:1234/v1", "require_ticket": True}
        self.seed_file(original)
        before = self.config_file.read_bytes()
        for key in ("allow_unsandboxed_nisi", "nisi_activity_log", "check_python", "require_ticket"):
            with self.subTest(key=key):
                done = self.invoke("set", key, "private-value")
                self.assertEqual(done.returncode, 2)
                self.assertIn(f"edit {key!r} in config.json by hand".encode(), done.stderr)
                self.assertIn(b"author_model, model_base_url, reviewer_base_url, reviewer_model", done.stderr)
                self.assertNotIn(b"private-value", done.stdout + done.stderr)
                self.assertEqual(self.config_file.read_bytes(), before)

    def test_refuses_unknown_key_without_changing_file(self):
        self.seed_file({"require_ticket": True})
        before = self.config_file.read_bytes()
        done = self.invoke("set", "unknown", "private-value")
        self.assertEqual(done.returncode, 2)
        self.assertIn(b"'unknown' is not a known key", done.stderr)
        self.assertNotIn(b"by hand", done.stderr)
        self.assertIn(b"author_model, model_base_url, reviewer_base_url, reviewer_model", done.stderr)
        self.assertNotIn(b"private-value", done.stdout + done.stderr)
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_rejects_non_loopback_url_without_changing_file(self):
        self.seed_file({"model_base_url": "http://127.0.0.1:1234/v1"})
        before = self.config_file.read_bytes()
        done = self.invoke("set", "model_base_url", "https://example.com")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_rejects_same_model_case_insensitively(self):
        self.seed_file({"author_model": "Qwen", "reviewer_model": "other"})
        before = self.config_file.read_bytes()
        done = self.invoke("set", "reviewer_model", "qWEN")
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"different", done.stderr)
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_rejects_bad_model_id(self):
        done = self.invoke("set", "author_model", "bad model id")
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"model ID", done.stderr)

    def test_preserves_other_existing_keys(self):
        original = {"keychain_service": "custom-service", "max_output_tokens": 2048}
        self.seed_file(original)
        done = self.invoke("set", "author_model", "writer")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.read_file(), {**original, "author_model": "writer"})

    def test_unsets_supported_optional_values(self):
        for key in ("author_model", "reviewer_model", "reviewer_base_url"):
            with self.subTest(key=key):
                self.seed_file({key: "old-value", "keychain_service": "kept"})
                done = self.invoke("set", key, "")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn(key, self.read_file())
                self.assertEqual(self.read_file()["keychain_service"], "kept")
                done = self.invoke("set", key, "null")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn(key, self.read_file())

    def test_wrong_argument_counts_print_usage(self):
        for args in (
            (),
            ("path", "extra"),
            ("show", "extra"),
            ("set",),
            ("set", "author_model"),
            ("set", "author_model", "x", "extra"),
        ):
            with self.subTest(args=args):
                done = self.invoke(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn(b"config show|path|set", done.stderr)
                self.assertEqual(done.stdout, b"")
