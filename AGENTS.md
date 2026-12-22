# AGENTS.md

Guidance for coding agents using this repository. Start with
[README.md](README.md), [CONTRIBUTING.md](CONTRIBUTING.md), and
[SECURITY.md](SECURITY.md). History and attribution:
[CHANGELOG.md](CHANGELOG.md), [PROVENANCE.md](PROVENANCE.md),
[docs/release-notes/v0.2.0.md](docs/release-notes/v0.2.0.md),
[docs/release-notes/v0.3.0.md](docs/release-notes/v0.3.0.md),
[docs/release-notes/next.md](docs/release-notes/next.md).

## Overview

AGIW MCP is a local stdio MCP server for one machine. It reports whether
online code mode can run here, can send optional advisory questions to
TypeSafe's Jev model, and can run one Nisi v0.3.3 workflow on file contents
the caller supplies. The six tools are `agiw_readiness`, `agiw_status`,
`agiw_consent`, `agiw_jev_pre`, `agiw_jev_post`, and `agiw_nisi_run`. Python
3.10 or newer, standard library only. Node.js 22 or newer is required for a
real Nisi run. Apache-2.0. Maintained by Louis Calata. The latest published tag and
current main both keep package version `0.3.0`.

## Ethos

Keep the server local and honest. It does not read or write the caller's
project, does not execute generated code, and does not send telemetry.
`COMPLETED` means that run's checks passed. It is not a verdict that the
proposal is right, and applying the files is a separate human decision. Jev
answers are advisory. On "initiate online code mode" with no task, call
`agiw_readiness` and report `READY` or the first missing prerequisite and its
fix. Start nothing else. Consent to contact TypeSafe is the person's own act.
Fail closed on vendor hashes, tickets, keys, and model URLs.

## Repository map

- `src/agiw_mcp/`: the server. `__main__.py` is the CLI and, with no
  arguments, the stdio entry. `rpc.py` speaks JSON-RPC. `tools.py` registers
  the six tools. `readiness.py` checks prerequisites in order. `consent.py`
  holds the disclosure. `jev.py` and `keys.py` call TypeSafe. `nisi.py`
  verifies the bundle and runs one workflow. `nisi_runner.mjs` is this
  server's host runner. `tickets.py` admits claim tickets. `config.py`,
  `net.py`, `questions.py`, `activity.py`, and `errors.py` support them.
- `src/agiw_mcp/vendor/nisi/`: pinned public Nisi v0.3.3. The host runner is outside that bundle.
- `tests/`: `unittest` modules. They do not use the network.
- `scripts/scrub_check.py`, `scripts/stdio_handshake.py`,
  `scripts/installed_smoke.py`, `scripts/suite_compat.py`.
- `scripts/vendor-sync.py` and `scripts/NISI_SYNC.md` — Nisi release sync and bump instructions.
- `.github/workflows/ci.yml`: CI. `pyproject.toml`: metadata and Ruff.

## Commands

From a checkout with Python 3.10 or newer and an activated virtual
environment, install the linter and builder with
`python3 -m pip install ruff==0.17.4 build`. Scrub prints
`scrub check passed`. `compileall -q` is silent on success. Tests end with
`OK`. `python3 -m build` writes `dist/`.

```bash
python3 scripts/scrub_check.py
python3 -m compileall -q src
ruff check src tests scripts
ruff format --check src tests scripts
PYTHONDONTWRITEBYTECODE=1 PYTHONWARNINGS=error python3 -B scripts/run_unittest.py discover -s tests -v
python3 -m build
```

## CI

`.github/workflows/ci.yml` runs on pushes to `main` and on all pull requests.
Permissions are `contents: read`. Linux jobs use GitHub-hosted Ubuntu.
The checked-in workflow selects the self-hosted macOS (`mac-m5`) and
Windows (`pc-win`) runners only for pushes to upstream `main`. It selects
GitHub-hosted runners for pull requests and pushes to a fork's own `main`.
A pull request can edit the workflow it runs. Repository settings require
maintainer approval for fork pull request workflows from all external
contributors and default `GITHUB_TOKEN` to read-only.

- `lint`: Ruff 0.17.4, pinned. `ruff check` and `ruff format --check` on `src`,
  `tests`, and `scripts`. `Check vendored Nisi` verifies the file tree and the runtime pin offline.
- `test`: Python 3.10, 3.12, 3.13 and 3.14 with Node 22, plus Python 3.13 with
  Node 24, on Linux and macOS. Linux also tests Python 3.11 with Node 22.
  Scrub, `compileall -q src`, and unit tests. `fail-fast` is false.
- `python-only`: Python 3.12 with Node hidden, so the fake runner runs.
- `distribution`: `python -m build`, run the unit suite from the extracted
  sdist, then install the wheel and the sdist outside the checkout.
- `uv-git-install`: install this commit, `--version`, the stdio handshake, and MCP Inspector `tools/list`.
- `windows`: Python 3.12 and Node 22. Scrub, compile, and unit tests.
  Ticket-admission tests are skipped. Admission itself stays refused.
- `suite-compat`: clones AGIW Suite `main` and checks the shared Nisi bundle, the LICENSE bytes, and the Jev pin.

## Conventions

- One small pull request per concern. Branch from `main`. Never push to
  `main`. Merge only when CI is green.
- Docs stay plain and factual. No hype.
- Do not commit secrets. Match the existing Python modules:
  `from __future__ import annotations`, a copyright line, and
  `SPDX-License-Identifier: Apache-2.0`.
- Do not copy code from `old-phone-os` (GPL-3.0-or-later) into this Apache-2.0 repository. Code may flow from this repository to `old-phone-os`.
- Keep runtime dependencies empty. Tests stay on loopback fakes.
- Python style is [docs/python-style.md](docs/python-style.md). `ruff format`
  owns layout; the rule set, line length 120, target `py310`, and the
  per-file ignores are in `pyproject.toml`. `src/agiw_mcp/questions.py`
  ignores `E501` because that text is part of the consent disclosure.
- Use US spellings in documentation.
- A `ToolError` is an MCP result with `isError`, not a JSON-RPC protocol
  error. Unknown `config.json` keys are refused. A model URL must be
  loopback HTTP: `http://127.0.0.1...` or `http://[::1]...`.
- Leave `pyproject.toml` and `src/agiw_mcp/__init__.py` at version `0.3.0`
  until a new release is assigned. That string does not name later commits.

## Hard rules

- Do not create a git tag, a GitHub release, or a PyPI publication unless
  Louis has said yes for that release. Do not bump the version past `0.3.0`
  unless the maintainer assigns a release.
- This repository is not published to npm or PyPI. Direct users to the GitHub
  repository; check registry ownership before recommending a matching package.
- Never edit `AGIW.md`.
- Do not record raw device identifiers in source, tests, docs, issues, or
  log lines. That includes a machine id, a host UUID, a hostname, a MAC
  address, and a serial number. Ticket locks store an HMAC-SHA256 of the
  machine identity and of the process start identity, under `identity.key`
  (mode 0600) in the ticket directory. The raw values are not written.
  Recovery warnings and ticket refusals leave them out. A refusal names the
  ticket id only. `scripts/scrub_check.py` fails the tree on private home
  paths, RFC 1918 addresses, `.local` names, and known private host tokens.
- If a check was not run, write NOT_RUN. Do not report a pass you did not see.

## MCP

`SUPPORTED_PROTOCOLS` in `src/agiw_mcp/rpc.py` is `2025-11-25`, `2025-06-18`,
`2025-03-26`, and `2024-11-05`, newest first. Initialize echoes a requested
version when it is in that list. Any other version is answered with
`2025-11-25`. OpenCode's default `legacy` handshake, through `2025-11-25`, is
answered unchanged.

The server is dual-era. A request whose `params._meta` carries the
`io.modelcontextprotocol/protocolVersion` key is answered statelessly as
protocol `2026-07-28` (`MODERN_PROTOCOLS`) without an `initialize` first:
`server/discover`, `tools/list`, and `tools/call` add `resultType`, the cache
hints `ttlMs` and `cacheScope` where the revision requires them, and `_meta`
server identity. Such a request must name `2026-07-28` and carry an
`io.modelcontextprotocol/clientCapabilities` object; a missing or malformed
field is `-32602`, and another version is `-32022`. `initialize` is always
legacy. A request without the version key, including one that carries other
`io.modelcontextprotocol/` keys such as `related-task`, gets its legacy frame.

With no CLI arguments the process is the MCP server, and stdout carries only
newline-delimited JSON-RPC frames. Diagnostics go to stderr and carry no
request content. `--version`, `readiness`, `status`, and `consent` are human
commands. MCP clients do not send them.

Only `agiw_nisi_run` may emit optional `notifications/progress`, and only for a
string or integer `_meta.progressToken`; treat booleans as absent.
Other tools ignore progress metadata. Preserve the one-writer rule: workers
hand validated events to the main loop, which alone writes stdout. Keep event
fields closed and host-composed; never forward raw runner text. Cap forwarding
at 64 events and count all runner stdout bytes toward the existing 16 MiB
limit. Progress starts at count 1, increases monotonically, and has no `total`.
Include `message: "<stage> attempt <n> <status>"` only for negotiated protocol
`2025-03-26` or newer. Do not emit progress after cancellation or the final
result. Without a valid token, keep MCP stdout frames unchanged.

Update `src/agiw_mcp/vendor/nisi/` through `scripts/vendor-sync.py` as described
in `scripts/NISI_SYNC.md`. Keep the generated package and manifest together.
Update the pins in `nisi.py` and the release record in `PROVENANCE.md` when
bumping Nisi. Merge the matching AGIW Suite bundle to `main` before the MCP
bump so `suite-compat` verifies the same release.

A ticket is `{ticketId, claimState, writeScope, owner}`. Only `Granted` or
`Active` is admitted. It is optional unless `require_ticket` is true
(`TICKET_REQUIRED` if missing). Every path must lie inside `writeScope`.
Scopes compare case-insensitively and under Unicode normalization. Equal
scopes and `/` prefixes overlap and are refused before Node starts. Windows
device names in a scope part are refused.

After admission, `agiw_nisi_run` checks Node before it creates the temporary
directory. A Node whose help lists no permission flag is refused with
`NODE_SANDBOX_UNAVAILABLE` unless `allow_unsandboxed_nisi` is true in
`config.json`. Keep that key out of the environment variables and out of the
tool arguments. A failed `node --help` refuses with `NODE_UNAVAILABLE`.

If `check_python` is set in `config.json`, the run probes that absolute
interpreter after ticket admission and before temporary-directory creation,
using fixed `-I -S -B` flags and a 3 second timeout. Only strict `X.Y.Z`
version output is accepted; this adds no minimum-version gate. Failure returns
`CHECK_PYTHON_UNAVAILABLE` without the path and releases any admitted ticket.
The key is not an environment override or tool argument. `null` is invalid;
control characters C0, DEL and C1 are refused. The Python checker is outside
Node's permission model, and the selected interpreter and server launch
environment are trusted. No minimum Python version is enforced for the
selected interpreter; the checker is tested on Python 3.12 and newer. Older builds reject the key,
so remove it before downgrading.

The ticket is released when the run ends, including on failure. On Windows,
admission raises `TICKET_UNSUPPORTED_PLATFORM` before the ticket directory is
touched. State lives in `tickets/` under the config directory, or in the
absolute path `AGIW_MCP_TICKET_DIR`. A lock whose local owner is confirmed
dead can be reclaimed after 60 seconds. Missing or unverifiable owner data
stays fail-closed.

Consent is the SHA-256 of the disclosure in `consent.py`. A changed disclosure
invalidates a stored grant. `agiw_jev_pre` and `agiw_jev_post` refuse with
`CONSENT_REQUIRED` before a key lookup or a network call. `agiw_consent` can
`show` or `revoke`. It cannot grant (`CONSENT_USER_ONLY`). Granting is
`agiw-mcp consent grant` in an interactive terminal. The confirmation is the
two words "I agree". Do not write `consent.json` and do not automate that prompt.
