# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""In-memory stdio session for progress and cancellation tests."""

from __future__ import annotations

from contextlib import contextmanager
import json
import queue
import threading
from unittest import mock

from support import NISI_EVENT as _EVENT

from agiw_mcp import nisi, rpc

_ABSENT = object()


class _Input:
    def __init__(self):
        self.frames = queue.Queue()
        self.sent = 0
        self.reads = 0
        self.reading = threading.Condition()

    def readline(self, _limit):
        with self.reading:
            self.reads += 1
            self.reading.notify_all()
        return self.frames.get()

    def send(self, message):
        self.sent += 1
        self.frames.put(json.dumps(message).encode("utf-8") + b"\n")

    def close(self):
        self.frames.put(b"")

    def posted(self, timeout=2):
        """Wait until the reader has queued every sent frame for the server and asked for another."""
        with self.reading:
            return self.reading.wait_for(lambda: self.reads > self.sent, timeout)


class _Output:
    def __init__(self):
        self.frames = queue.Queue()
        self.writes = []
        self.writers = set()

    def write(self, raw):
        self.writes.append(raw)
        self.writers.add(threading.get_ident())
        self.frames.put(json.loads(raw))

    def flush(self):
        pass


class _Session:
    def __init__(self, events):
        self.stdin = _Input()
        self.stdout = _Output()
        self.started = threading.Event()
        self.release = threading.Event()
        self.callback = None
        self.events = events
        self.thread = threading.Thread(target=rpc.serve, args=(self.stdin, self.stdout))

    def tool(self, _name, _args):
        self.callback = getattr(nisi._CANCEL, "progress", None)
        if self.callback:
            for event in self.events:
                self.callback(event)
        self.started.set()
        self.release.wait(5)
        return {"outcome": "COMPLETED"}, False

    def call(self, token=_ABSENT, *, name="agiw_nisi_run", meta=_ABSENT):
        params = {"name": name, "arguments": {}}
        if meta is not _ABSENT:
            params["_meta"] = meta
        elif token is not _ABSENT:
            params["_meta"] = {"progressToken": token}
        self.stdin.send({"jsonrpc": "2.0", "id": "run", "method": "tools/call", "params": params})

    def next(self):
        return self.stdout.frames.get(timeout=2)

    def ping(self, identifier="ping"):
        self.stdin.send({"jsonrpc": "2.0", "id": identifier, "method": "ping"})

    def finish(self):
        self.release.set()
        replies = []
        while True:
            reply = self.next()
            replies.append(reply)
            if reply.get("id") == "run":
                return replies


@contextmanager
def _session(test, events=(_EVENT,), *, version="2025-06-18"):
    session = _Session(events)
    with mock.patch.object(rpc, "call_tool", side_effect=session.tool):
        session.thread.start()
        try:
            if version is not None:
                session.stdin.send(
                    {
                        "jsonrpc": "2.0",
                        "id": "init",
                        "method": "initialize",
                        "params": {"protocolVersion": version},
                    }
                )
                initialized = session.next()
                test.assertEqual(initialized["result"]["capabilities"], {"tools": {"listChanged": False}})
            yield session
        finally:
            session.release.set()
            session.stdin.close()
            session.thread.join(timeout=3)
            test.assertFalse(session.thread.is_alive(), "stdio server did not stop")


def cancel_frame(identifier):
    """A notifications/cancelled frame for one request id."""
    return {
        "jsonrpc": "2.0",
        "method": "notifications/cancelled",
        "params": {"requestId": identifier},
    }


def recording_tool(session, calls):
    """A call_tool stand-in that records the tool name and runs the session tool."""

    def call_tool(name, args):
        calls.append(name)
        return session.tool(name, args)

    return call_tool


def block_on_frame_id(original_write, blocked, resume, identifier="hold", wait=2):
    """Stall stdout before writing the frame with this id so the queue can fill."""

    def blocking_write(output, raw):
        if json.loads(raw).get("id") == identifier:
            blocked.set()
            resume.wait(wait)
        return original_write(output, raw)

    return blocking_write
