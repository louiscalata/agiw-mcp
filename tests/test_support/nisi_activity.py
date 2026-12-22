# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Shared Nisi activity-log fixtures. The secret strings must never appear in the log."""

from __future__ import annotations

import datetime as dt
import json
import os
import random
import unittest

HEX = "a" * 64
GOOD = {
    "outcome": "COMPLETED",
    "inputFingerprint": HEX,
    "candidateFingerprint": HEX,
    "repairAttempts": 0,
    "sandbox": "node-permission",
    "ticketed": False,
    "nisiVersion": "0.3.3",
    "elapsedMs": 12,
}
POSIX = unittest.skipIf(os.name != "posix", "POSIX file modes and links")

_BROKEN = "def add(a, b):\n    return a - b\n"
SECRET_TASK = "TASK-SECRET-7f3a make add actually add"
SECRET_BODY = "# BODY-SECRET-91bc\n" + _BROKEN
SECRET_PATH = "private-area-5d2e/calc.py"
ARGS = {
    "task": SECRET_TASK,
    "files": [{"path": SECRET_PATH, "content": SECRET_BODY}],
    "acceptance_criteria": ["CRITERION-SECRET-44aa"],
}

STAMP = "2026-01-02T03:04:05Z"


class FixedDatetime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 1, 2, 3, 4, 5, 987654, tzinfo=dt.timezone.utc).astimezone(tz)


def expected_line(fields: dict) -> bytes:
    # The log is opened in text mode on Windows, so a line ends in CRLF there.
    line = json.dumps({"at": STAMP, **fields}, sort_keys=True, separators=(",", ":"))
    return (line + os.linesep).encode("ascii")


def good_fields(rng: random.Random) -> dict:
    return {
        "outcome": rng.choice(["COMPLETED", "REPAIR_LIMIT", "REFUSED", "A", "A" * 64]),
        "inputFingerprint": rng.choice([None, "0" * 64, "a1" * 32, "f" * 64]),
        "candidateFingerprint": rng.choice([None, "1" * 64, "b2" * 32, "e" * 64]),
        "repairAttempts": rng.choice([None, 0, 1, 999, 1000]),
        "sandbox": rng.choice([None, "none", "node-permission"]),
        "ticketed": rng.choice([False, True]),
        "nisiVersion": rng.choice(["0.2.0", "1.0.0", "999.999.999", "001.002.003"]),
        "elapsedMs": rng.choice([0, 1, 12, 10**12]),
    }


def generated_fields(rng: random.Random, index: int) -> dict:
    fields = good_fields(rng)
    if index % 4 == 0:
        return fields
    key = rng.choice(list(fields))
    if index % 11 == 0:
        fields.pop(key)
    elif index % 13 == 0:
        fields["unknown"] = "not stored"
    else:
        fields[key] = rng.choice(
            [None, True, False, -1, 1001, 0.5, "", "text\n", "a" * 63, "A" * 65, [], {}, "none", 0]
        )
    return fields
