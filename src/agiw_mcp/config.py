# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Configuration, the per-OS config directory and private file writes.

The config file is optional and closed: unknown keys are refused. Five values
can also come from the environment so an MCP client entry can carry them:
AGIW_MCP_BASE_URL (the legacy name AGIW_MCP_MODEL_BASE_URL is used only when
AGIW_MCP_BASE_URL is unset), AGIW_MCP_AUTHOR_MODEL, AGIW_MCP_REVIEWER_MODEL and
AGIW_MCP_REASONING_EFFORT and AGIW_MCP_REVIEWER_BASE_URL. reviewer_base_url
(optional, loopback only like model_base_url) sends the reviewer's chat requests
to a different local server; when unset the reviewer uses model_base_url.
Reasoning effort accepts "none", "low", "medium" or
"high"; the default is unset (None), so no reasoning_effort field is added to
Nisi's chat requests.
require_ticket (default false) makes agiw_nisi_run refuse any request without an
admissible claim ticket; a ticket passed in the arguments is enforced either way.
allow_unsandboxed_nisi (default false) lets agiw_nisi_run start on a Node whose
help lists no permission-model flag; by default such a run is refused with
NODE_SANDBOX_UNAVAILABLE. The key is read only from config.json: no environment
variable sets it and it is not a tool argument. The environment still chooses
which config.json is read (AGIW_MCP_CONFIG_DIR, or APPDATA, XDG_CONFIG_HOME and
the home directory), so whoever sets the server's launch environment can select
a file that sets it.
nisi_activity_log (default false) turns on nisi-activity.jsonl, a local record of Nisi runs
(hashes, codes and counts, no text). It is also file-only: no environment variable or tool argument sets it.
check_python optionally selects an absolute interpreter path for Python syntax
checks. It is also file-only; an unset key keeps the server's interpreter.
The Jev endpoint is not configurable.
"""

from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit

from .errors import ToolError
from .jsonutil import unique_object_pairs

APP_DIR_NAME = "agiw-mcp"
CONFIG_FILE = "config.json"
MAX_CONFIG_BYTES = 65536

DEFAULT_BASE_URL = "http://127.0.0.1:1234/v1"
DEFAULT_SERVICE = "agiw-mcp"
DEFAULT_ACCOUNT = "typesafe"
DEFAULT_JEV_MODEL = "jev-1.16.0"
DEFAULT_MAX_OUTPUT_TOKENS = 4096

_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,255}\Z")
_ITEM_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_JEV_MODEL = re.compile(r"jev-(?:latest|[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})\Z")
_KEYS = frozenset(
    {
        "model_base_url",
        "reviewer_base_url",
        "author_model",
        "reviewer_model",
        "keychain_service",
        "keychain_account",
        "jev_model",
        "max_output_tokens",
        "reasoning_effort",
        "require_ticket",
        "allow_unsandboxed_nisi",
        "check_python",
        "nisi_activity_log",
    }
)
_ENV = {
    "model_base_url": "AGIW_MCP_BASE_URL",
    "author_model": "AGIW_MCP_AUTHOR_MODEL",
    "reviewer_model": "AGIW_MCP_REVIEWER_MODEL",
    "reasoning_effort": "AGIW_MCP_REASONING_EFFORT",
    "reviewer_base_url": "AGIW_MCP_REVIEWER_BASE_URL",
}
REASONING_EFFORTS = ("none", "low", "medium", "high")


def test_mode() -> bool:
    """True only when the test suite set AGIW_MCP_TEST_MODE=1."""
    return os.environ.get("AGIW_MCP_TEST_MODE") == "1"


def config_dir() -> Path:
    override = os.environ.get("AGIW_MCP_CONFIG_DIR")
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise ConfigError("CONFIG_DIR_INVALID", "AGIW_MCP_CONFIG_DIR must be an absolute path.")
        return path
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        # A relative value would put consent and logs under the current directory: ignore it, as for XDG below.
        return (Path(base) if base and Path(base).is_absolute() else Path.home() / "AppData" / "Roaming") / APP_DIR_NAME
    base = os.environ.get("XDG_CONFIG_HOME")
    if base and Path(base).is_absolute():
        return Path(base) / APP_DIR_NAME
    return Path.home() / ".config" / APP_DIR_NAME


def display_path(path) -> str:
    """Show a path with the home directory replaced by ~.

    On Windows the home prefix matches either separator and ignores case, so
    `C:\\Users\\Me` and `c:/users/me` are the same home.
    """
    text = str(path)
    try:
        home = str(Path.home())
    except (RuntimeError, KeyError):
        return text
    if os.name == "nt":
        relative = _relative_to_home(text, home)
        if relative is None:
            return text
        return "~" if relative == "" else "~/" + relative
    if home and home not in ("/", "\\") and (text == home or text.startswith(home + os.sep)):
        return "~" + text[len(home) :]
    return text


def _split_display_path(text: str) -> list[str]:
    return [part for part in text.replace("\\", "/").split("/") if part]


def _relative_to_home(text: str, home: str) -> str | None:
    text_parts = _split_display_path(text)
    home_parts = _split_display_path(home)
    if not home_parts or len(text_parts) < len(home_parts):
        return None
    if not all(text_parts[index].casefold() == home_parts[index].casefold() for index in range(len(home_parts))):
        return None
    return "/".join(text_parts[len(home_parts) :])


def validate_loopback_base_url(value, name: str = "model_base_url") -> str:
    """Accept only http://127.0.0.1[:port][/path] or http://[::1][:port][/path]."""
    if not isinstance(value, str) or not 1 <= len(value) <= 512:
        raise ValueError(f"{name} must be a string")
    parts = urlsplit(value)
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"{name} has an invalid port") from exc
    if (
        parts.scheme != "http"
        or parts.hostname not in ("127.0.0.1", "::1")
        or parts.username is not None
        or parts.password is not None
        or "?" in value
        or "#" in value
        or "\\" in value
        or any(ord(c) < 33 for c in value)
    ):
        raise ValueError(f"{name} must be http://127.0.0.1 or http://[::1] without credentials, query or fragment")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError(f"{name} has an invalid port")
    return value.rstrip("/")


@dataclasses.dataclass(frozen=True)
class Config:
    model_base_url: str = DEFAULT_BASE_URL
    author_model: str | None = None
    reviewer_model: str | None = None
    keychain_service: str = DEFAULT_SERVICE
    keychain_account: str = DEFAULT_ACCOUNT
    jev_model: str = DEFAULT_JEV_MODEL
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    # Sent as `reasoning_effort` on Nisi's chat requests. Reasoning models on LM Studio return empty content
    # under JSON-schema output unless this is "none"; unset sends nothing, as before.
    reasoning_effort: str | None = None
    # When true, agiw_nisi_run refuses requests without an admissible claim ticket (see tickets.py).
    require_ticket: bool = False
    # When true, agiw_nisi_run may start on a Node that lists no permission-model flag (sandbox "none").
    # File only: deliberately absent from _ENV.
    allow_unsandboxed_nisi: bool = False
    # Optional separate loopback server for the reviewer; None means use model_base_url.
    reviewer_base_url: str | None = None
    source: str = "defaults"
    # File-only syntax-check interpreter; None keeps the interpreter running this server.
    check_python: str | None = None
    # File-only, off by default: when true, agiw_nisi_run appends one line per validated call to
    # nisi-activity.jsonl (see activity.py). Deliberately absent from _ENV.
    nisi_activity_log: bool = False

    @property
    def chat_endpoint(self) -> str:
        return self.model_base_url + "/chat/completions"

    @property
    def effective_reviewer_base_url(self) -> str:
        return self.reviewer_base_url or self.model_base_url

    @property
    def reviewer_chat_endpoint(self) -> str:
        return self.effective_reviewer_base_url + "/chat/completions"

    @property
    def reviewer_models_endpoint(self) -> str:
        return self.effective_reviewer_base_url + "/models"

    @property
    def models_endpoint(self) -> str:
        return self.model_base_url + "/models"

    def public(self) -> dict:
        return {
            "model_base_url": self.model_base_url,
            "author_model": self.author_model,
            "reviewer_model": self.reviewer_model,
            "keychain_service": self.keychain_service,
            "keychain_account": self.keychain_account,
            "jev_model": self.jev_model,
            "max_output_tokens": self.max_output_tokens,
            "reasoning_effort": self.reasoning_effort,
            "require_ticket": self.require_ticket,
            "reviewer_base_url": self.reviewer_base_url,
            "allow_unsandboxed_nisi": self.allow_unsandboxed_nisi,
            "check_python": display_path(self.check_python) if self.check_python is not None else None,
            "nisi_activity_log": self.nisi_activity_log,
            "source": self.source,
        }


class ConfigError(ToolError):
    pass


def _validate(values: dict) -> dict:  # noqa: C901 - one check per config key
    out = {}
    for key, value in values.items():
        if key == "model_base_url":
            out[key] = validate_loopback_base_url(value)
        elif key == "reviewer_base_url":
            out[key] = None if value is None else validate_loopback_base_url(value, "reviewer_base_url")
        elif key in ("author_model", "reviewer_model"):
            if value is not None and (not isinstance(value, str) or not _MODEL_ID.fullmatch(value)):
                raise ValueError(f"{key} must be a model ID such as qwen3-coder-30b")
            out[key] = value
        elif key in ("keychain_service", "keychain_account"):
            if not isinstance(value, str) or not _ITEM_NAME.fullmatch(value):
                raise ValueError(f"{key} must use letters, digits, dot, underscore or hyphen")
            out[key] = value
        elif key == "jev_model":
            if not isinstance(value, str) or not _JEV_MODEL.fullmatch(value):
                raise ValueError("jev_model must look like jev-1.14.0 or jev-latest")
            out[key] = value
        elif key == "max_output_tokens":
            if type(value) is not int or not 256 <= value <= 32768:
                raise ValueError("max_output_tokens must be an integer from 256 to 32768")
            out[key] = value
        elif key == "reasoning_effort":
            if value is not None and value not in REASONING_EFFORTS:
                raise ValueError("reasoning_effort must be none, low, medium or high")
            out[key] = value
        elif key in ("require_ticket", "allow_unsandboxed_nisi", "nisi_activity_log"):
            if type(value) is not bool:
                raise ValueError(f"{key} must be true or false")
            out[key] = value
        elif key == "check_python":
            if (
                not isinstance(value, str)
                or not 1 <= len(value) <= 1024
                or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)
                or not Path(value).is_absolute()
            ):
                raise ValueError(
                    "check_python must be an absolute path of 1 to 1024 characters without control characters"
                )
            out[key] = value
    return out


def _read_file(path: Path) -> dict:
    try:
        # O_NONBLOCK: a FIFO here must not block the server; symlinks are still followed.
        with open(path, "rb", opener=open_nonblocking) as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise OSError("not a regular file")
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ConfigError("CONFIG_UNREADABLE", "The config file could not be read.") from exc
    if len(raw) > MAX_CONFIG_BYTES:
        raise ConfigError("CONFIG_INVALID", "The config file is larger than 64 KB.")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object_pairs)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ConfigError("CONFIG_INVALID", "The config file is not valid JSON.") from exc
    if not isinstance(value, dict):
        raise ConfigError("CONFIG_INVALID", "The config file must contain a JSON object.")
    unknown = sorted(set(value) - _KEYS)
    if unknown:
        raise ConfigError("CONFIG_INVALID", "The config file has unknown keys: " + ", ".join(unknown[:5]) + ".")
    return value


def open_nonblocking(path, flags):
    """An open() opener that cannot block on a FIFO; callers then refuse anything but a regular file."""
    return os.open(path, flags | getattr(os, "O_NONBLOCK", 0))


def load_config() -> Config:
    path = config_dir() / CONFIG_FILE
    values = _read_file(path)
    source = "file" if values else "defaults"
    for key, env_name in _ENV.items():
        env_value = os.environ.get(env_name)
        if key == "model_base_url" and not env_value:
            env_value = os.environ.get("AGIW_MCP_MODEL_BASE_URL")
        if env_value:
            values[key] = env_value
            source = "file+env" if source in ("file", "file+env") else "env"
    try:
        checked = _validate(values)
    except ValueError as exc:
        raise ConfigError("CONFIG_INVALID", "Configuration value refused: " + str(exc) + ".") from None
    return Config(source=source, **checked)


def config_file_path() -> Path:
    return config_dir() / CONFIG_FILE


def ensure_private_dir(path: Path) -> None:
    if path.parent != path and not path.parent.exists():
        ensure_private_dir(path.parent)
    path.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def write_private_json(path: Path, value: dict) -> None:
    """Write JSON atomically with mode 0600 where the platform supports it."""
    ensure_private_dir(path.parent)
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, temp_name = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
