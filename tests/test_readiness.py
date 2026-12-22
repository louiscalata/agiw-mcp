# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import io
import os
import shutil
import socket
import subprocess
import time
import unittest
from unittest import mock

from support import FakeModelServer, IsolatedTestCase

from agiw_mcp import __main__ as cli
from agiw_mcp import __version__, nisi, readiness, rpc, tools

GOOD_NODE = ("/usr/local/bin/node", (22, 13, 0))


class ReadinessTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(nisi, "find_node", return_value=GOOD_NODE)
        self.find_node = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(nisi, "permission_base", return_value=["--permission"])
        self.permission_base = patcher.start()
        self.addCleanup(patcher.stop)
        self.models = FakeModelServer()
        self.addCleanup(self.models.close)

    def configure(self, author="author-model", reviewer="reviewer-model"):
        self.write_config(model_base_url=self.models.base + "/v1", author_model=author, reviewer_model=reviewer)

    def missing(self):
        result = readiness.evaluate()
        self.assertEqual(result["status"], "NOT_READY")
        self.assertIn("fix", result["missing"])
        self.assertTrue(result["missing"]["fix"])
        return result["missing"]["id"]

    def make_ready(self):
        self.configure()
        os.environ["TYPESAFE_API_KEY"] = "tsk_fake_" + "0123456789"
        self.grant_consent()

    def test_ready_when_everything_is_present(self):
        self.make_ready()
        result = readiness.evaluate()
        self.assertEqual(result["status"], "READY", result)
        self.assertEqual(
            [row["id"] for row in result["checks"]],
            ["python", "config", "node", "nisi", "models", "consent", "jev_key"],
        )

    def test_list_models_ignores_non_string_ids(self):
        with mock.patch.object(
            readiness,
            "request_json",
            return_value=(200, {"data": [{"id": ["x"]}, {"id": "model-1"}, {"id": None}, {"id": {"x": 1}}]}),
        ):
            listed, failed = readiness._list_models("http://127.0.0.1:1234/v1/models", "model_base_url")
        self.assertIsNone(failed)
        self.assertEqual(listed, {"model-1"})

    def test_separate_reviewer_server_is_probed_for_the_reviewer(self):
        reviewer_server = FakeModelServer(models=("reviewer-model",))
        self.addCleanup(reviewer_server.close)
        self.models.models = ["author-model"]
        self.write_config(
            model_base_url=self.models.base + "/v1",
            reviewer_base_url=reviewer_server.base + "/v1",
            author_model="author-model",
            reviewer_model="reviewer-model",
        )
        row = readiness.check_models(readiness.load_config())
        self.assertTrue(row["ok"], row)
        self.assertIn(reviewer_server.base, row["detail"])
        reviewer_server.models = ["other-model"]
        row = readiness.check_models(readiness.load_config())
        self.assertFalse(row["ok"])
        self.assertIn("reviewer_model", row["detail"])
        self.assertIn("reviewer_base_url", row["fix"])
        reviewer_server.close()
        row = readiness.check_models(readiness.load_config())
        self.assertFalse(row["ok"])
        self.assertIn("reviewer_base_url", row["fix"])

    def test_key_is_never_looked_up_before_consent(self):
        # On Linux the Secret Service lookup returns the secret, so nothing may probe it before consent.
        self.configure()
        # readiness turns exceptions into rows, so count calls instead of raising from the mock.
        with mock.patch.object(readiness.keys, "key_presence", return_value={"present": True, "source": "x"}) as probe:
            for stop_at_first in (True, False):
                result = readiness.evaluate(stop_at_first=stop_at_first)
                self.assertEqual(result["status"], "READY", result)
                self.assertEqual(result["jev"]["status"], "NOT_READY")
            status, is_error = tools.call_tool("agiw_status", {})
            self.assertFalse(is_error, status)
            self.assertEqual(probe.call_count, 0)
            self.grant_consent()
            readiness.evaluate(stop_at_first=False)
            self.assertEqual(probe.call_count, 1)

    def test_order_and_first_missing(self):
        self.make_ready()
        del os.environ["TYPESAFE_API_KEY"]
        self.assertEqual(readiness.evaluate()["jev"]["checks"][-1]["id"], "jev_key")
        self.assertEqual(readiness.evaluate()["jev"]["status"], "NOT_READY")
        self.find_node.return_value = (None, None)
        self.assertEqual(self.missing(), "node")

    def test_old_node(self):
        self.make_ready()
        self.find_node.return_value = ("/usr/bin/node", (20, 11, 1))
        self.assertEqual(self.missing(), "node")

    def test_node_without_permission_model_fails_the_node_check(self):
        self.make_ready()
        self.permission_base.return_value = None
        result = readiness.evaluate()
        self.assertEqual(result["status"], "NOT_READY")
        self.assertEqual(result["missing"]["id"], "node")
        self.assertIn("permission", result["missing"]["detail"])
        self.assertIn("allow_unsandboxed_nisi", result["missing"]["fix"])
        self.assertIn("--permission", result["missing"]["fix"])
        self.assertEqual([row["id"] for row in result["checks"]], ["python", "config", "node"])
        status, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertEqual(status["node"]["sandbox"], "none")
        self.assertFalse(status["prerequisites"]["node"])
        self.assertIs(status["config"]["allow_unsandboxed_nisi"], False)

    def test_node_without_permission_model_is_ready_when_config_allows_it(self):
        self.make_ready()
        self.write_config(
            model_base_url=self.models.base + "/v1",
            author_model="author-model",
            reviewer_model="reviewer-model",
            allow_unsandboxed_nisi=True,
        )
        self.permission_base.return_value = None
        result = readiness.evaluate()
        self.assertEqual(result["status"], "READY", result)
        node = [row for row in result["checks"] if row["id"] == "node"][0]
        self.assertIn("allow_unsandboxed_nisi", node["detail"])
        status, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertEqual(status["node"]["sandbox"], "none")
        self.assertTrue(status["prerequisites"]["node"])
        self.assertIs(status["config"]["allow_unsandboxed_nisi"], True)

    def test_node_sandbox_label_in_status_and_readiness(self):
        self.make_ready()
        status, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertEqual(status["node"]["sandbox"], "node-permission")
        node = [row for row in readiness.evaluate()["checks"] if row["id"] == "node"][0]
        self.assertTrue(node["ok"])
        self.assertIn("node-permission", node["detail"])

    def test_failed_permission_probe_fails_the_node_check(self):
        self.make_ready()
        self.permission_base.side_effect = nisi.ToolError("NODE_UNAVAILABLE", "probe failed")
        result = readiness.evaluate()
        self.assertEqual(result["missing"]["id"], "node")
        self.assertIn("node --help", result["missing"]["fix"])
        status, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertIsNone(status["node"]["sandbox"])
        self.assertFalse(status["prerequisites"]["node"])

    def test_missing_or_old_node_is_not_probed_and_reports_no_sandbox(self):
        self.make_ready()
        for found in ((None, None), ("/usr/bin/node", None), ("/usr/bin/node", (20, 11, 1))):
            self.find_node.return_value = found
            self.assertEqual(self.missing(), "node")
            status, error = tools.call_tool("agiw_status", {})
            self.assertFalse(error)
            self.assertIsNone(status["node"]["sandbox"], found)
        self.permission_base.assert_not_called()

    def test_node_without_permission_model_fails_without_a_valid_config(self):
        # No usable configuration means the default applies: an unsandboxed Node is not allowed.
        self.permission_base.return_value = None
        for row in (readiness.check_node(), readiness.check_node(None)):
            self.assertFalse(row["ok"], row)
            self.assertIn("allow_unsandboxed_nisi", row["fix"])
        # A config that tries to set the key with a non-boolean is invalid, so it does not opt out.
        self.write_config(
            model_base_url=self.models.base + "/v1",
            author_model="author-model",
            reviewer_model="reviewer-model",
            allow_unsandboxed_nisi="yes",
        )
        status, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertFalse(status["prerequisites"]["config"])
        self.assertEqual(status["node"]["sandbox"], "none")
        self.assertFalse(status["prerequisites"]["node"])
        result = readiness.evaluate(stop_at_first=False)
        node = [row for row in result["checks"] if row["id"] == "node"][0]
        self.assertFalse(node["ok"], node)

    def test_consent_missing(self):
        self.configure()
        os.environ["TYPESAFE_API_KEY"] = "tsk_fake_" + "0123456789"
        self.assertEqual(readiness.evaluate()["status"], "READY")
        self.assertEqual(readiness.evaluate()["jev"]["status"], "NOT_READY")

    def test_models_not_configured_or_identical(self):
        self.assertEqual(self.missing(), "models")
        self.configure(author="same", reviewer="same")
        result = readiness.evaluate()
        self.assertIn("same model", result["missing"]["detail"])

    def test_model_not_listed(self):
        self.configure(reviewer="absent-model")
        result = readiness.evaluate()
        self.assertEqual(result["missing"]["id"], "models")
        self.assertIn("absent-model", result["missing"]["fix"])

    def test_endpoint_down(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        self.write_config(model_base_url=f"http://127.0.0.1:{port}/v1", author_model="a", reviewer_model="b")
        result = readiness.evaluate()
        self.assertEqual(result["missing"]["id"], "models")
        self.assertIn("Start your local", result["missing"]["fix"])

    def test_hanging_endpoint_is_bounded(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        port = listener.getsockname()[1]
        self.write_config(model_base_url=f"http://127.0.0.1:{port}/v1", author_model="a", reviewer_model="b")
        started = time.monotonic()
        result = readiness.evaluate()
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual(result["missing"]["id"], "models")

    def test_tampered_vendor_is_detected(self):
        copy = self.tmp / "vendor"
        shutil.copytree(nisi.VENDOR_DIR, copy)
        target = copy / "package" / "workflow" / "engine.mjs"
        target.write_bytes(target.read_bytes() + b"\n// changed\n")
        with mock.patch.object(nisi, "VENDOR_DIR", copy):
            self.assertEqual(self.missing(), "nisi")
        extra = self.tmp / "vendor2"
        shutil.copytree(nisi.VENDOR_DIR, extra)
        (extra / "package" / "extra.mjs").write_text("export {};\n")
        with self.assertRaises(nisi.NisiError):
            nisi.verify_vendor(extra)

    def test_no_exception_escapes(self):
        with mock.patch.object(readiness, "check_node", side_effect=RuntimeError("boom /secret/path")):
            result = readiness.evaluate()
        self.assertEqual(result["missing"]["id"], "node")
        self.assertNotIn("/secret/path", str(result))

    def test_tool_takes_no_arguments_and_starts_nothing(self):
        result, error = tools.call_tool("agiw_readiness", {})
        self.assertFalse(error)
        self.assertEqual(self.models.calls, [])
        result, error = tools.call_tool("agiw_readiness", {"task": "x"})
        self.assertTrue(error)

    def test_status_has_no_secrets_and_uses_tilde(self):
        self.make_ready()
        key = os.environ["TYPESAFE_API_KEY"]
        with (
            mock.patch.object(tools, "git_revision", return_value="a1b2c3d"),
            mock.patch.object(tools, "_git_version", return_value="0.2.0.dev4+ga1b2c3d"),
        ):
            result, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        rendered = str(result)
        self.assertNotIn(key, rendered)
        self.assertTrue(result["prerequisites"]["consent"])
        self.assertEqual(result["nisi"]["version"], "0.3.3")
        self.assertEqual(result["server"]["version"], "0.2.0.dev4+ga1b2c3d")
        self.assertEqual(result["server"]["revision"], "a1b2c3d")

    def test_status_version_falls_back_without_git(self):
        with mock.patch.object(tools, "git_revision", return_value=None):
            result, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error, result)
        self.assertEqual(result["server"]["version"], tools.__version__)
        home = os.path.expanduser("~")
        if str(self.tmp).startswith(home):
            self.assertNotIn(home + os.sep, result["configDir"])

    def test_status_checkout_version_differs_from_package_and_initialize_versions(self):
        revision = "a1b2c3d"
        development_version = f"{__version__}.dev4+g{revision}"
        with (
            mock.patch.object(tools, "git_revision", return_value=revision) as revision_lookup,
            mock.patch.object(
                tools.subprocess,
                "run",
                side_effect=[
                    subprocess.CompletedProcess([], 0, "4\n", ""),
                    subprocess.CompletedProcess([], 1, "", ""),
                ],
            ),
            mock.patch.object(cli, "git_revision", return_value=revision),
            mock.patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            self.assertEqual(cli.main(["--version"]), 0)
            cli_version = output.getvalue().strip()
            status, error = tools.call_tool("agiw_status", {})
            initialized = rpc.handle(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {}},
                }
            )
        revision_lookup.assert_called_once_with()
        self.assertFalse(error, status)
        self.assertEqual(status["server"]["version"], development_version)
        self.assertEqual(status["server"]["revision"], revision)
        self.assertEqual(cli_version, f"agiw-mcp {__version__} ({revision})")
        self.assertEqual(initialized["result"]["serverInfo"]["version"], __version__)

    def test_status_revision_is_null_when_git_metadata_is_unavailable(self):
        with mock.patch.object(tools, "git_revision", return_value=None):
            result, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error, result)
        self.assertIsNone(result["server"]["revision"])

    def test_git_version_preserves_release_fallbacks(self):
        for count, tagged in (("4", 0), ("0", 1), ("-1", 1), ("invalid", 1)):
            with (
                self.subTest(count=count, tagged=tagged),
                mock.patch.object(
                    tools.subprocess,
                    "run",
                    side_effect=[
                        subprocess.CompletedProcess([], 0, count, ""),
                        subprocess.CompletedProcess([], tagged, "", ""),
                    ],
                ),
            ):
                self.assertEqual(tools._git_version("a1b2c3d"), __version__)
        for failure in (OSError(), subprocess.TimeoutExpired("git", 2)):
            with self.subTest(failure=failure), mock.patch.object(tools.subprocess, "run", side_effect=failure):
                self.assertEqual(tools._git_version("a1b2c3d"), __version__)
        with mock.patch.object(tools.subprocess, "run") as run:
            self.assertEqual(tools._git_version(None), __version__)
        run.assert_not_called()


class StatusAndModelTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        for patcher in (
            mock.patch.object(nisi, "find_node", return_value=GOOD_NODE),
            mock.patch.object(nisi, "permission_base", return_value=["--permission"]),
            mock.patch.object(
                readiness,
                "request_json",
                return_value=(200, {"data": [{"id": "author-model"}, {"id": "reviewer-model"}]}),
            ),
        ):
            patched = patcher.start()
            self.addCleanup(patcher.stop)
        self.models = patched

    def configure(self, author="author-model", reviewer="reviewer-model"):
        self.write_config(model_base_url="http://127.0.0.1:1235/v1", author_model=author, reviewer_model=reviewer)

    def test_neither_model_listed_points_to_the_server_port(self):
        self.configure(author="missing-author", reviewer="missing-reviewer")
        result = readiness.evaluate()
        missing = result["missing"]
        self.assertEqual(missing["id"], "models")
        self.assertIn("http://127.0.0.1:1235/v1/models", missing["detail"])
        self.assertIn("different server", missing["detail"].lower())
        self.assertIn("port", missing["detail"].lower())
        self.assertIn("model_base_url", missing["fix"])
        self.assertIn("AGIW_MCP_BASE_URL", missing["fix"])
        self.models.assert_called_once_with(
            "http://127.0.0.1:1235/v1/models", timeout=readiness.PROBE_TIMEOUT, max_bytes=1024 * 1024
        )

    def test_only_one_missing_model_does_not_suggest_wrong_server(self):
        for author, reviewer, missing_role in (
            ("missing-author", "reviewer-model", "author_model"),
            ("author-model", "missing-reviewer", "reviewer_model"),
        ):
            with self.subTest(role=missing_role):
                self.configure(author=author, reviewer=reviewer)
                missing = readiness.evaluate()["missing"]
                self.assertIn(missing_role, missing["detail"])
                self.assertNotIn("different server", missing["detail"])

    def test_status_with_broken_config(self):
        self.write_config(unknown_key=True)
        result, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertIsNone(result["config"])
        self.assertIn("unknown keys", result["configError"])
        self.assertFalse(result["prerequisites"]["config"])
        self.models.assert_not_called()

    def test_status_with_tampered_vendor(self):
        copy = self.tmp / "vendor-status"
        shutil.copytree(nisi.VENDOR_DIR, copy)
        target = copy / "package" / "workflow" / "engine.mjs"
        target.write_bytes(target.read_bytes() + b"\n// tampered\n")
        with mock.patch.object(nisi, "VENDOR_DIR", copy):
            result, error = tools.call_tool("agiw_status", {})
        self.assertFalse(error)
        self.assertEqual(
            result["nisi"], {"version": nisi.NISI_VERSION, "verified": False, "code": "NISI_HASH_MISMATCH"}
        )
        self.assertFalse(result["prerequisites"]["nisi"])


if __name__ == "__main__":
    unittest.main()
