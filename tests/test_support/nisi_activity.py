# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Shared Nisi activity-log fixtures. The secret strings must never appear in the log."""

from __future__ import annotations

import os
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
