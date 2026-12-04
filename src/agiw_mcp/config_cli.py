# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Human commands for inspecting and editing supported config.json values."""

from __future__ import annotations

import json
import sys

from . import config

USAGE = "usage: agiw-mcp config show|path|set KEY VALUE"
_EDITABLE = frozenset({"author_model", "reviewer_model", "model_base_url", "reviewer_base_url"})
_OPTIONAL = frozenset({"author_model", "reviewer_model", "reviewer_base_url"})


def run(args: list[str]) -> int:
    if args == ["path"]:
        try:
            path = config.config_file_path()
        except config.ConfigError as exc:
            sys.stderr.write(exc.message + "\n")
            return 1
        sys.stdout.write(config.display_path(path) + "\n")
        return 0
    if args == ["show"]:
        try:
            value = config.load_config().public()
        except config.ConfigError as exc:
            sys.stderr.write(exc.message + "\n")
            return 1
        sys.stdout.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        return 0
    if len(args) != 3 or args[0] != "set":
        sys.stderr.write(USAGE + "\n")
        return 2
    _, key, text = args
    if key not in _EDITABLE:
        if key in config._KEYS:
            sys.stderr.write(f"refused: edit {key!r} in config.json by hand.\n")
        else:
            sys.stderr.write(f"refused: {key!r} is not a known key.\n")
        sys.stderr.write(f"config set accepts: {', '.join(sorted(_EDITABLE))}\n")
        return 2

    try:
        path = config.config_file_path()
        values = config._read_file(path)
        value = None if key in _OPTIONAL and text in ("", "null") else text
        config._validate({key: value})
        merged = dict(values)
        if value is None and key in _OPTIONAL:
            merged.pop(key, None)
        else:
            merged[key] = value
        config._validate(merged)
        author, reviewer = merged.get("author_model"), merged.get("reviewer_model")
        if author is not None and reviewer is not None and author.casefold() == reviewer.casefold():
            raise ValueError("author_model and reviewer_model must be different")
        config.write_private_json(path, merged)
    except config.ConfigError as exc:
        sys.stderr.write(exc.message + "\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    except OSError:
        sys.stderr.write("The config file could not be written.\n")
        return 1
    sys.stdout.write(f"{config.display_path(path)} (keys: {', '.join(sorted(merged))})\n")
    return 0
