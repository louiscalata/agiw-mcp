# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Shared JSON-RPC frames and in-memory stdio exchange."""

from __future__ import annotations

import io
import json

from agiw_mcp import rpc

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


def exchange(*frames: bytes) -> list[dict]:
    stdin = io.BytesIO(b"".join(frames))
    stdout = io.BytesIO()
    rpc.serve(stdin, stdout)
    return [json.loads(line) for line in stdout.getvalue().splitlines()]


def frame(message) -> bytes:
    return json.dumps(message).encode() + b"\n"


def initialize(version: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "init",
        "method": "initialize",
        "params": {**INIT["params"], "protocolVersion": version},
    }
