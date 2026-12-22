# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Record one activity line, then die with SIGKILL during the next append.

The parent checks that the partial tail is repaired by a later successful record.
argv: kind ("record" or "record_nisi"), log file name, prefix length, JSON fields.
"""

from __future__ import annotations

import json
import os
import signal
import sys

from agiw_mcp import activity


def main() -> None:
    kind, log_name, prefix_text, fields_json = sys.argv[1:5]
    record = {"record": activity.record, "record_nisi": activity.record_nisi}[kind]
    prefix = int(prefix_text)
    fields = json.loads(fields_json)
    real_open, real_write = os.open, os.write
    fds: set[int] = set()
    record(**fields)

    def tracked_open(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path).endswith(log_name):
            fds.add(fd)
        return fd

    def crash_after_prefix(fd, data):
        if fd in fds:
            real_write(fd, data[: min(prefix, len(data) - 1)])
            os.kill(os.getpid(), signal.SIGKILL)
        return real_write(fd, data)

    activity.os.open = tracked_open
    activity.os.write = crash_after_prefix
    record(**fields)


if __name__ == "__main__":
    main()
