# Copyright 2026 AGIW MCP contributors
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import datetime as dt
import json
import os
import random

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
