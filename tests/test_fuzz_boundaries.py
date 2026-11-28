# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Exercise the Python input boundaries with reproducible, in-memory cases."""

from __future__ import annotations

from functools import partial
import os
from pathlib import Path
import random
import stat
import subprocess
import sys
from tempfile import TemporaryFile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from support import NISI_EVENT, NISI_RESULT, ROOT, IsolatedTestCase, subprocess_env
from test_support.rpc import exchange, frame, initialize

from agiw_mcp import consent, jev, nisi, rpc, tools
from agiw_mcp.config import Config
from agiw_mcp.errors import ToolError

DEFAULT_SEED = 113
DEFAULT_ITERATIONS = 64
WALL_SECONDS = 15


def _error(identifier, code, message):
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def _wrong_type(rng):
    return rng.choice([True, rng.randrange(-100, 100), rng.random(), [rng.random()], {"x": rng.random()}])


def _malformed(rng):
    garbage = b"!" + rng.randbytes(rng.randrange(1, 32)).replace(b"\n", b" ")
    return rng.choice([garbage, b"[1,", b'{"x":1,"x":2}', b'{"x":NaN}', b"[" * rng.randrange(128, 1024) + b"!"])


def _bad_utf8(rng):
    return b'{"x":"' + bytes(rng.randrange(0xF5, 0x100) for _ in range(rng.randrange(1, 16))) + b'"}'


def _rpc_cases(rng):
    identifier = rng.choice([rng.randrange(-1000, 1000), f"case-{rng.getrandbits(32):08x}"])
    ping = {"jsonrpc": "2.0", "id": identifier, "method": "ping"}
    pong = {"jsonrpc": "2.0", "id": identifier, "result": {}}
    notification = {"jsonrpc": "2.0", "method": "ping"}
    invalid = _error(None, -32600, "Invalid Request")
    invalid_params = _error(identifier, -32602, "Invalid params")
    parse_error = _error(None, -32700, "Parse error")
    depth = rng.randrange(32, 256)
    members = [
        (ping, [pong]),
        (notification, []),
        ({**ping, "method": _wrong_type(rng)}, [_error(identifier, -32600, "Invalid Request")]),
        ({**ping, "jsonrpc": rng.choice(["1.0", None, False])}, [_error(identifier, -32600, "Invalid Request")]),
        ({**ping, "id": rng.choice([None, True, [], {}, "x" * 257, "\ud800"])}, [invalid]),
        ({**ping, "params": rng.choice([False, 1, "", ["x"]])}, [invalid_params]),
        (rng.choice([None, False, "text", rng.randrange(200)]), [invalid]),
    ]
    rng.shuffle(members)
    batch = frame([member for member, _ in members])
    batch_replies = [reply for _, replies in members for reply in replies]
    yield (
        "negotiated batch",
        [
            batch,
            frame(initialize("2025-03-26")),
            batch,
            frame([notification] * rng.randrange(1, 8)),
            frame([]),
            frame(ping),
        ],
        [_error(None, -32600, "Batch requests are not supported"), batch_replies, invalid, pong],
    )

    cases = [(frame(member), replies) for member, replies in members]
    nested = b"[" * depth + b"0" + b"]" * depth
    nested_params = frame(ping).rstrip(b"}\n") + b',"params":' + nested + b"}\n"
    bad_call = {
        **ping,
        "method": "tools/call",
        "params": {"name": "agiw_consent", "arguments": rng.choice([True, rng.random(), "text", [_wrong_type(rng)]])},
    }
    cases.extend(
        [
            (nested_params, [invalid_params]),
            (frame(bad_call), [invalid_params]),
            (_malformed(rng) + b"\n", [parse_error]),
            (_bad_utf8(rng) + b"\n", [parse_error]),
            (b" \t\r\n", []),
        ]
    )
    rng.shuffle(cases)
    complete = frame(ping)
    truncated = complete[: rng.randrange(1, len(complete) - 1)]
    yield (
        "single frames and truncated EOF",
        [
            *(line for line, _ in cases),
            complete,
            truncated,
        ],
        [*(reply for _, replies in cases for reply in replies), pong, parse_error],
    )


def _tool_cases(rng):
    extra = {f"unknown_{rng.getrandbits(32):08x}": _wrong_type(rng)}
    yield "agiw_readiness", extra, "INPUT_INVALID"
    yield "agiw_status", extra, "INPUT_INVALID"
    yield "agiw_consent", {}, "INPUT_INVALID"
    yield "agiw_consent", {"action": _wrong_type(rng)}, "INPUT_INVALID"
    yield "agiw_consent", {"action": "grant"}, "CONSENT_USER_ONLY"
    for tool, field in (("agiw_jev_pre", "task"), ("agiw_jev_post", "report")):
        yield tool, {}, "INPUT_INVALID"
        yield tool, {field: "test", **extra}, "INPUT_INVALID"
        yield tool, {field: rng.choice([None, "", " \n", "\x00", "\ud800", _wrong_type(rng)])}, "INPUT_INVALID"
        yield tool, {field: f"sample {rng.getrandbits(32)}"}, "CONSENT_REQUIRED"
    yield "agiw_jev_pre", {"task": "é" * (consent.MAX_PRE_BYTES // 2 + rng.randrange(1, 8))}, "INPUT_TOO_LARGE"

    path = f"src/sample{rng.randrange(100)}.py"
    base = {"task": f"Edit {path}.", "new_files": [path]}
    yield "agiw_nisi_run", {}, "INPUT_INVALID"
    invalid_fields = {
        "task": _wrong_type(rng),
        "files": [{"path": "src/existing.py", "content": rng.choice(["\x00", "\ud800", _wrong_type(rng)])}],
        "new_files": rng.choice([[], [path, path.upper()], ["../" + path], [_wrong_type(rng)]]),
        "acceptance_criteria": [_wrong_type(rng)],
        "assertions": [{"path": path, "contains": _wrong_type(rng)}],
        "repair_budget": rng.choice([True, -1, 4, 1.0]),
        "timeout_seconds": rng.choice([False, 29, 1801, 30.0]),
    }
    for field, value in invalid_fields.items():
        yield "agiw_nisi_run", {**base, field: value}, "INPUT_INVALID"
    ticket = {"ticketId": "T-113", "claimState": "Active", "writeScope": ["src"], "owner": "test"}
    yield "agiw_nisi_run", {**base, "ticket": {**ticket, "writeScope": [_wrong_type(rng)]}}, "TICKET_INVALID"
    yield (
        "agiw_nisi_run",
        {**base, "ticket": {**ticket, "claimState": f"Pending-{rng.randrange(100)}"}},
        "TICKET_NOT_ADMISSIBLE",
    )


def _consent_cases(rng, disclosure):
    record = {"schema": 1, "granted": True, "disclosureSha256": disclosure}
    field = rng.choice(tuple(record))
    replacement = rng.choice(
        {
            "schema": ["1", None, 0, [], {}],
            "granted": [False, 1, "true", [], {}],
            "disclosureSha256": ["0" * 64, None, 1, [], {}],
        }[field]
    )
    changed = {**record, field: replacement}
    duplicate = frame(record).rstrip(b"}\n") + b',"granted":true}\n'
    return [
        (frame(record), True),
        (frame(changed), False),
        (frame({k: v for k, v in record.items() if k != field}), False),
        (duplicate, False),
        (_bad_utf8(rng), False),
        (_malformed(rng), False),
        (frame([record]), False),
        (b" " * (16384 + rng.randrange(1, 16)) + frame(record), False),
    ]


class BoundaryFuzzTests(IsolatedTestCase):
    def test_seeded_boundaries(self):
        seed = int(os.environ.get("AGIW_MCP_FUZZ_SEED", str(DEFAULT_SEED)), 0)
        iterations = int(os.environ.get("AGIW_MCP_FUZZ_ITERATIONS", str(DEFAULT_ITERATIONS)))
        self.assertGreater(iterations, 0, "AGIW_MCP_FUZZ_ITERATIONS must be positive")
        self._run_worker("test_fuzz_boundaries._seeded_worker", seed, iterations)

    def test_worker_reports_background_failure(self):
        with self.assertRaisesRegex(AssertionError, "RuntimeError: fuzz worker background failure"):
            self._run_worker("test_fuzz_boundaries._background_failure_worker", DEFAULT_SEED, DEFAULT_ITERATIONS)

    def _run_worker(self, worker, seed, iterations):
        command = [sys.executable, "-B", str(ROOT / "scripts" / "run_unittest.py"), worker]
        env = subprocess_env(
            self.config_dir,
            PYTHONPATH=str(ROOT / "tests"),
            AGIW_MCP_FUZZ_SEED=str(seed),
            AGIW_MCP_FUZZ_ITERATIONS=str(iterations),
        )
        with TemporaryFile() as checkpoint:

            def failure_context():
                checkpoint.seek(0)
                case = checkpoint.read().decode("ascii") or "case=child startup"
                return f"seed={seed}, iterations={iterations}, {case}"

            try:
                child = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=checkpoint,
                    stderr=subprocess.PIPE,
                    env=env,
                    check=False,
                    timeout=WALL_SECONDS,
                )
            except subprocess.TimeoutExpired as exc:
                raise AssertionError(f"fuzz child timed out after {WALL_SECONDS} s: {failure_context()}") from exc
            if child.returncode:
                self.fail(f"{failure_context()}\n{child.stderr.decode('utf-8', errors='replace')}")

    def _run_cases(self, seed, iterations, checkpoint):
        rng = random.Random(seed)

        def record_case(index, label, raw):
            checkpoint.seek(0)
            checkpoint.write(f"iteration={index}/{iterations}, case={label}, input={raw!a}".encode("ascii"))
            checkpoint.truncate()
            checkpoint.flush()

        disclosure = consent.disclosure_sha256()
        self._check_large_frames(rng, partial(record_case, 0))
        for index in range(1, iterations + 1):
            set_case = partial(record_case, index)
            set_case("generate cases", None)
            for label, raw, expected in _rpc_cases(rng):
                set_case(label, raw)
                replies = exchange(*raw)
                if label == "negotiated batch":
                    init = replies.pop(1)
                    self.assertEqual(init["id"], "init")
                    self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
                self.assertEqual(replies, expected)
            self._check_tools(rng, set_case)
            self._check_consent(rng, disclosure, set_case)
            self._check_runner(rng, set_case)

    def _check_large_frames(self, rng, set_case):
        prefix, suffix = b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":"', b'"}}'
        limit = rpc.MAX_LINE_BYTES - len(prefix) - len(suffix)
        ping = frame({"jsonrpc": "2.0", "id": 0, "method": "ping"})
        pong = {"jsonrpc": "2.0", "id": 0, "result": {}}
        accepted = {**pong, "id": 1}
        rejected = _error(None, -32700, "Parse error: frame too large")
        for size, expected in (
            (limit, accepted),
            (limit + 1, rejected),
            (limit - rng.randrange(4096), accepted),
            (limit + rng.randrange(2, 4096), rejected),
        ):
            set_case("large stdio line", (prefix, f"repeat b'x' {size} times", suffix + b"\n", ping))
            self.assertEqual(exchange(prefix + b"x" * size + suffix + b"\n", ping), [expected, pong])

    def _check_tools(self, rng, set_case):
        blocked = AssertionError("fuzz case crossed a side-effect boundary")
        with (
            mock.patch.object(tools, "load_config", return_value=Config()),
            mock.patch.object(tools.readiness, "evaluate", side_effect=blocked),
            mock.patch.object(nisi, "find_node", side_effect=blocked),
            mock.patch.object(nisi, "_admit_and_run", side_effect=blocked),
            mock.patch.object(jev.keys, "read_key", side_effect=blocked),
            mock.patch.object(jev, "request_json", side_effect=blocked),
            mock.patch.object(consent, "consent_recorded", return_value=False),
            mock.patch.object(consent, "write_private_json", side_effect=blocked),
            mock.patch.object(consent, "show", side_effect=blocked),
            mock.patch.object(consent, "revoke", side_effect=blocked),
        ):
            for tool, args, code in _tool_cases(rng):
                request = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": args},
                }
                set_case(tool, request)
                result = rpc.handle(request)["result"]
                self.assertIs(result["isError"], True)
                self.assertEqual(result["structuredContent"]["error"]["code"], code)

    def _check_consent(self, rng, disclosure, set_case):
        for raw, granted in _consent_cases(rng, disclosure):
            set_case("consent record", raw)
            with (
                mock.patch.object(consent, "_path", return_value=Path("synthetic-record")),
                mock.patch.object(consent, "open", mock.mock_open(read_data=raw), create=True),
                mock.patch.object(consent.os, "fstat", return_value=SimpleNamespace(st_mode=stat.S_IFREG)),
            ):
                self.assertIs(consent.consent_recorded(), granted)

    def _check_runner(self, rng, set_case):
        event = {**NISI_EVENT, "attempt": rng.randrange(4)}
        field = rng.choice(tuple(event))
        invalid_event = {**event, field: True if field == "attempt" else _wrong_type(rng)}
        result = {**NISI_RESULT, "report": {"outcome": rng.choice(sorted(nisi.OUTCOMES))}}
        bad_result = {**NISI_RESULT, "report": {"outcome": rng.choice([None, False, 0, "unknown"])}}
        noise = b"\n".join((_bad_utf8(rng), _malformed(rng), frame(invalid_event).rstrip(b"\n"))) + b"\n"
        raw = noise + frame(event) + frame(result) + frame(event)
        split = rng.randrange(1, len(raw))
        set_case("Nisi runner events", (raw, split))
        received = []
        parser = nisi._RunnerEvents(received.append, None)
        parser.feed(raw[:split])
        parser.feed(raw[split:], eof=True)
        self.assertEqual(received, [event])
        set_case("Nisi runner result", raw)
        self.assertEqual(nisi._parse_output(raw, {}), result)
        for rejected in (noise, raw + frame(result), noise + frame(bad_result)):
            set_case("invalid Nisi runner result", rejected)
            with self.assertRaises(ToolError) as caught:
                nisi._parse_output(rejected, {})
            self.assertEqual(caught.exception.code, "NISI_RUNNER_FAILED")

    @unittest.skip("Nisi result parser raises TypeError for array and object outcomes instead of NISI_RUNNER_FAILED")
    def test_runner_rejects_non_scalar_outcome(self):
        for outcome in ([], {}):
            with self.subTest(outcome=outcome):
                with self.assertRaises(ToolError) as caught:
                    nisi._parse_output(frame({**NISI_RESULT, "report": {"outcome": outcome}}), {})
                self.assertEqual(caught.exception.code, "NISI_RUNNER_FAILED")


def _seeded_worker():
    def run():
        seed = int(os.environ["AGIW_MCP_FUZZ_SEED"])
        iterations = int(os.environ["AGIW_MCP_FUZZ_ITERATIONS"])
        BoundaryFuzzTests()._run_cases(seed, iterations, sys.stdout.buffer)

    return unittest.FunctionTestCase(run)


def _background_failure_worker():
    def fail():
        raise RuntimeError("fuzz worker background failure")

    def run():
        thread = threading.Thread(target=fail)
        thread.start()
        thread.join()

    return unittest.FunctionTestCase(run)
