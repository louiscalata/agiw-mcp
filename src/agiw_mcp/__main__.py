# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Entry point. With no arguments, serve MCP on stdio.

Human commands (never used by MCP clients):
  agiw-mcp --version
  agiw-mcp --help
  agiw-mcp readiness [--all] | status
  agiw-mcp consent show | grant | revoke
"""

from __future__ import annotations

import json
from pathlib import Path
import signal
import subprocess
import sys
import threading

from . import __version__

USAGE = (
    "usage: agiw-mcp [--version | --help | readiness [--all] | status | consent show|grant|revoke"
    " | config show|path|set KEY VALUE]"
)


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


def help_text() -> str:
    from .config import ConfigError, config_file_path

    try:
        where = str(config_file_path())
    except ConfigError:  # an invalid AGIW_MCP_CONFIG_DIR must not break --help
        where = "(AGIW_MCP_CONFIG_DIR is invalid; it must be an absolute path)"
    return f"""{USAGE}

With no arguments, agiw-mcp serves MCP on stdin and stdout.

Commands:
  --version          Print the version.
  --help, -h, help   Print this text.
  readiness          Check the local prerequisites and stop at the first failure.
                     Exit 0 when READY, 1 otherwise.
  readiness --all    Same, but report every check so you can fix them in one pass.
  status             Print the full status JSON (the agiw_status tool's report).
  consent show       Show what would be sent to TypeSafe and whether consent is recorded.
  consent grant      Record consent (interactive terminal only).
  consent revoke     Remove the recorded consent.
  config show|path|set KEY VALUE
                     Show, locate or change the model settings.

Configuration file: {where}

Environment overrides:
  AGIW_MCP_CONFIG_DIR           Absolute path of the configuration directory.
  AGIW_MCP_BASE_URL             Local model server URL (loopback only).
  AGIW_MCP_AUTHOR_MODEL         Author model id.
  AGIW_MCP_REVIEWER_MODEL       Reviewer model id.
  AGIW_MCP_REVIEWER_BASE_URL    Separate loopback server for the reviewer.
  AGIW_MCP_REASONING_EFFORT     none, low, medium or high.
"""


def _print(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def _consent_cli(action: str) -> int:
    from . import consent
    from .errors import ToolError

    if action == "show":
        try:
            info = consent.show()
        except ToolError as exc:
            print(exc.message, file=sys.stderr)
            return 1
        print(info["disclosure"])
        print(f"Consent recorded: {'yes' if info['granted'] else 'no'}")
        return 0
    if action == "revoke":
        try:
            _print(consent.revoke())
        except ToolError as exc:
            print(exc.message, file=sys.stderr)
            return 1
        return 0
    if action == "grant":
        print(consent.disclosure_text())
        if not sys.stdin.isatty():
            print("Refused: run this in an interactive terminal to grant consent.", file=sys.stderr)
            return 2
        print()
        print("To allow agiw-mcp to send the items above to TypeSafe, type the two words")
        print('"I agree" (without the quotes) and press Return. Anything else records nothing.')
        try:
            answer = input("> ")
        except (EOFError, KeyboardInterrupt):
            print("\nConsent was not recorded.")
            return 1
        # Accept the phrase with any case, surrounding quotes or trailing full stops; nothing else.
        if answer.strip().strip("'\"").rstrip(".").strip().casefold() != "i agree":
            print('Consent was not recorded. Run the command again and type only the two words "I agree".')
            return 1
        try:
            _print(consent.grant(consent.disclosure_sha256()))
        except ToolError as exc:
            print(exc.message, file=sys.stderr)
            return 1
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if not args:
        from .rpc import serve

        class Shutdown(BaseException):
            pass

        def shutdown(signum, _frame):
            # Unwind the run's finally blocks before exiting. Repeated signals must not interrupt cleanup.
            for name in previous:
                signal.signal(name, signal.SIG_IGN)
            raise Shutdown(signum)

        previous = {}
        if threading.current_thread() is threading.main_thread():
            for name in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
                if name is not None:
                    previous[name] = signal.signal(name, shutdown)
        try:
            return serve()
        except Shutdown as exc:
            return 128 + exc.args[0]
        except KeyboardInterrupt:
            return 0
        finally:
            for name, handler in previous.items():
                signal.signal(name, handler)
    if args == ["--version"]:
        revision = git_revision()
        suffix = f" ({revision})" if revision else ""
        print(f"agiw-mcp {__version__}{suffix}")
        return 0
    if args in (["--help"], ["-h"], ["help"]):
        print(help_text(), end="")
        return 0
    if args in (["readiness"], ["readiness", "--all"]):
        from .readiness import evaluate

        result = evaluate(stop_at_first=args == ["readiness"])
        _print(result)
        return 0 if result["status"] == "READY" else 1
    if args == ["status"]:
        from .tools import status_tool

        _print(status_tool({}))
        return 0
    return _subcommand(args)


def _subcommand(args: list[str]) -> int:
    if args[0] == "config":
        from .config_cli import run

        return run(args[1:])
    if len(args) == 2 and args[0] == "consent":
        return _consent_cli(args[1])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
