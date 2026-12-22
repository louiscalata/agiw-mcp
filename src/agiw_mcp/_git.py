# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Git revision lookup shared by the CLI and status report."""

from __future__ import annotations

from pathlib import Path
import subprocess


def git_revision() -> str | None:
    """Return this source checkout's short revision, or None outside a Git checkout."""
    package_dir = Path(__file__).resolve().parent
    try:
        root = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=package_dir,
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        ).stdout.strip()
        try:
            relative_package = package_dir.relative_to(Path(root).resolve())
        except ValueError:
            return None
        tracked = subprocess.run(
            ["git", "-C", root, "ls-files", "--full-name"],
            cwd=package_dir,
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        )
        package_prefix = "" if relative_package == Path(".") else relative_package.as_posix().rstrip("/") + "/"
        if not any(line.startswith(package_prefix) for line in tracked.stdout.splitlines()):
            return None
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=package_dir,
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    revision = result.stdout.strip()
    return revision if revision and all(char in "0123456789abcdef" for char in revision) else None
