# AGIW MCP

[![CI](https://github.com/louiscalata/agiw-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/louiscalata/agiw-mcp/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-informational)

AGIW MCP is a local [Model Context Protocol](https://modelcontextprotocol.io) server: a readiness check for this machine, optional consent-gated questions to TypeSafe's Jev model, and one Nisi run on file contents you supply.

Install with Python 3.10+ using `uv` or `pipx`, then check the installation:

```bash
uv tool install "git+https://github.com/louiscalata/agiw-mcp@v0.2.0"
agiw-mcp --version
agiw-mcp status
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [LICENSE](LICENSE).

**Status:** v0.2.0 is the latest release. This README describes current main. [Quick start](#quick-start) lists the differences from v0.2.0. Requires Python 3.10+; Node.js 22+ is needed for a Nisi run. CI runs on macOS, Linux, and Windows. Apache-2.0; not published to PyPI. [Website](https://fortheloveof.studio/code/agiw-mcp/) · [Latest release](https://github.com/louiscalata/agiw-mcp/releases/tag/v0.2.0).

Changes since `v0.2.0` are summarized in [CHANGELOG.md](CHANGELOG.md). For changes in `v0.2.0`, see the [release notes](docs/release-notes/v0.2.0.md).

## Quick start

Install the `v0.2.0` GitHub release with one command, using [uv](https://docs.astral.sh/uv/) or pipx:

```bash
uv tool install "git+https://github.com/louiscalata/agiw-mcp@v0.2.0"
# or
pipx install "git+https://github.com/louiscalata/agiw-mcp@v0.2.0"
```

This README describes current main. The v0.2.0 release bundles Nisi v0.3.2 (`nisi.version` in `agiw-mcp status`). The release lacks `--help`, `readiness --all`, `config show|path|set`, Git revisions in `--version` and `status`, and JSON-RPC batches for `2025-03-26`. These are on main (install `@main`, see Other ways to install below) and are listed under [Unreleased](CHANGELOG.md#unreleased) in the changelog.

Then check it:

```bash
agiw-mcp --version
agiw-mcp status
```

`agiw-mcp --version` prints `agiw-mcp 0.2.0`. `agiw-mcp status` prints the full status JSON (versions, configuration and which prerequisites pass); the `agiw_status` tool returns the same report over MCP. On main, `--version` appends the short Git revision in parentheses and status includes it when Git metadata is available. Installed distributions of main without Git metadata report a null status revision and omit it from `--version`.

Other ways to install:

- Try it without installing: `uvx --from "git+https://github.com/louiscalata/agiw-mcp@v0.2.0" agiw-mcp --version`.
- Follow the default branch: drop `@v0.2.0`, or use `@main`. The package version stays `0.2.0` until a release is assigned; the Git revision identifies the source commit when metadata is available.
- From a clone: `git clone https://github.com/louiscalata/agiw-mcp.git`, then `pipx install .` or `uv tool install .` inside it.
- The earlier `v0.1.0` tag (`f69630a`) does not include later commits; its version string is `0.1.0`.

With no model ids configured, readiness exits 1 and does not start a server. It stops at the first failed check.

```bash
agiw-mcp readiness
```

On main, add `--all` to report every check in one run, and run `agiw-mcp --help` for the commands, the configuration file location and the environment overrides.

The JSON has `"status": "NOT_READY"` and `"missing": {"id": "models", ...}`. With Node 22 on `PATH` and no model ids, that is the first failed check. `READY` also needs two different model IDs. By default, both must appear in `GET <model_base_url>/models`. If `reviewer_base_url` is set, the author must appear in the author server's list and the reviewer in the reviewer server's list. See [Configuration file and environment variables](#configuration-file-and-environment-variables).

With no arguments, `agiw-mcp` speaks MCP on stdin and stdout. An initialize request for protocol `2025-03-26`, then `tools/list`, returned server `agiw-mcp` `0.2.0` and these tools: `agiw_readiness`, `agiw_status`, `agiw_consent`, `agiw_jev_pre`, `agiw_jev_post`, `agiw_nisi_run`. On main, the human-readable `status` command also reports the short Git revision when run from a checkout.

The legacy `initialize` handshake accepts `2025-11-25`, `2025-06-18`, `2025-03-26`, and `2024-11-05`.

On main, after negotiating `2025-03-26`, the stdio server accepts [JSON-RPC batches](https://modelcontextprotocol.io/specification/2025-03-26/basic#batching). Each admitted batch finishes with one response array when any members have replies. Valid notifications produce no reply. Send `initialize` as a separate message. Other versions use single-message framing. Before dispatch, the server reserves room for per-member errors within its 16 MiB response limit. If that reservation exceeds the limit, it returns a resource error for the batch.

The server is dual-era. A request whose `params._meta` carries the `io.modelcontextprotocol/protocolVersion` key is answered as protocol `2026-07-28` without an `initialize` first: `server/discover`, `tools/list` and `tools/call` add `resultType`, the cache hints `ttlMs` and `cacheScope` where the revision requires them, and `_meta` server identity. A request with that key must name `2026-07-28` and carry an `io.modelcontextprotocol/clientCapabilities` object. `initialize` itself is always legacy, and a request without that key, including one that carries other `io.modelcontextprotocol/` keys such as `related-task`, is answered exactly as before.

Config files for Claude Desktop, Cursor, Claude Code, Factory and OpenCode are in [Client setup](#client-setup).

## How it works

Say "initiate online code mode" with no task. The assistant should call `agiw_readiness` and report `READY`, or the first missing local prerequisite and its fix. That call starts no model, server or Nisi run; it does run `node --version` and `node --help` and, when `check_python` is set, the configured interpreter once to read its version (`<check_python> -I -S -B -c <fixed version script>`).

1. **Readiness** checks, in order: Python 3.10 or newer, configuration, Node.js 22 or newer on `PATH` whose `node --help` lists a permission flag (or `allow_unsandboxed_nisi` set to `true`), the vendored Nisi v0.3.3 hashes, an optional configured syntax-check interpreter, then the configured local OpenAI-compatible model servers. Configure two different model IDs. By default, both must appear in `GET <model_base_url>/models`. If `reviewer_base_url` is set, the author must appear in the author server's list and the reviewer in the reviewer server's list. Configuration, readiness and Nisi runs accept IPv4 and IPv6 loopback URLs (`http://127.0.0.1:<port>/...` or `http://[::1]:<port>/...`). The check stops at the first failure. Hostnames, HTTPS, other addresses, credentials, queries and fragments are refused, including an empty trailing `?` or `#`.
2. **Nisi** (`agiw_nisi_run`) runs one Nisi v0.3.3 workflow on the file contents in the request. A local author model drafts, static checks and your assertions run, a different local reviewer model reviews, and a short repair loop follows (`repair_budget` 0 to 3, default 1). You get proposed file contents and a report. The server never reads or writes your project and never runs the generated code. `COMPLETED` means those checks passed. It is not a verdict that the proposal is right.
3. **Jev** is optional and is not required for a Nisi run. `agiw_jev_pre` sends a task (at most 12 KiB) and `agiw_jev_post` sends a report (truncated to 12 KiB) to `https://api.typesafe.ai/v1/systemone`. The default model is `jev-1.14.0`. Both refuse until consent is recorded and a TypeSafe API key is available. The MCP tool can show or revoke consent. It cannot grant it. `agiw-mcp consent grant` asks in an interactive terminal. The answers are advisory.

After the local checks pass, readiness reports Jev on its own as `jev.status`: `READY` or `NOT_READY`. The key lookup waits until consent is recorded. On Linux that lookup returns the key and the server discards it.

One server process handles one tool call at a time. During a Nisi run, ping and cancellation still get a response.

For `agiw_nisi_run`, a client may include `_meta.progressToken` as a string or
integer to receive optional progress notifications; booleans and other types
are ignored. Other tools ignore progress tokens. Notifications report
validated host-runner adapter events for the `author`, `static`, `tests` and
`review` stages, with `started` or `finished` status. `finished` means the
adapter call settled; it does not mean the stage passed. The attempt number is
the engine's zero-based attempt. The notification's `progress` is a
monotonically increasing event count starting at 1; `total` is omitted. At
most 64 events are forwarded, and events may be dropped if the internal queue
is full. No progress is sent after cancellation or the result. The optional
`message` is `<stage> attempt <n> <status>` for negotiated protocol
`2025-03-26` or newer and is omitted for older protocols. A modern request
takes the version from that request's `_meta`, so `message` is present without
an `initialize`. There is no heartbeat between events. Notifications do not
establish that a client displays them or extends its request timeout. Without
a valid progress token, MCP stdout frames remain unchanged.

## What works, and what does not

**Works**

- The six tools above, on Python 3.10+. CI runs the tests on macOS and Linux with Python 3.10, 3.12, 3.13 and 3.14 on Node 22, plus Python 3.13 on Node 24. Linux also tests Python 3.11 on Node 22. Windows CI runs Python 3.12 and Node 22, and skips the ticket-admission tests.
- Dual-era MCP. Requests whose `params._meta` carries the `io.modelcontextprotocol/protocolVersion` key are answered statelessly as protocol `2026-07-28`. Legacy single-message requests retain their response format.
- An optional `check_python` interpreter for Nisi's Python syntax check.
- Main bundles Nisi v0.3.3 and the v0.2.0 release bundles Nisi v0.3.2. The bundle is checked against its manifest before a run. The same v0.3.3 bytes are in [AGIW Suite](https://github.com/louiscalata/agiw-suite) main. Suite does not launch this server. Both use Jev model `jev-1.14.0` and `https://api.typesafe.ai/v1/systemone`. Suite's command-line package allows Python 3.9; this server does not.
- No telemetry. The Jev activity log stores hashes, sizes and outcome codes, not your text. An optional, default-off record of Nisi runs (`nisi_activity_log`) stores hashes, codes, time and counts.

**Does not, yet**

- PyPI. Install from git or from a checkout. The `v0.2.0` tag is a GitHub release.
- Ticket admission on Windows. CI runs the other unit tests there. Admission is still refused (`TICKET_UNSUPPORTED_PLATFORM`) before the ticket directory is touched. Runs without a ticket still work there unless `require_ticket` is true.
- Readiness does not download models, start LM Studio, or open an MCP client. Claude Desktop, Cursor, Claude Code, Factory and OpenCode are not launched by these tests.
- OpenCode defaults to the `legacy` handshake, through protocol `2025-11-25`. The installed-package smoke checks modern discovery and tool listing over stdio without `initialize`. It does not launch OpenCode or any other MCP client.
- A live request to TypeSafe is not part of the tests. `agiw_jev_pre` and `agiw_jev_post` refuse until consent is recorded and a key is available. CI uses a local fake for the success path.
- Granting consent is not an OS user-presence check. Any same-user process that can write the config directory can change `consent.json`. This limit also applies to `v0.1.0`, whose README overstates the consent guarantee.
- `COMPLETED` does not apply files. You do that yourself, after reading the proposal.

## Tools

| Tool | What it does |
|---|---|
| `agiw_readiness` | The check above. Returns `READY` or the first missing prerequisite and its fix. |
| `agiw_status` | Versions, configuration and which prerequisites pass. No secrets. |
| `agiw_consent` | Show what Jev would receive, or revoke consent. Cannot grant it. |
| `agiw_jev_pre` | Advisory questions about a task before you start. |
| `agiw_jev_post` | Advisory questions about a result or report. |
| `agiw_nisi_run` | One local Nisi run on the file contents you pass in. |

## Setup details

Readiness and key errors refer to the headings in this section. The blocks below are the file formats and the program's own commands.

### Requirements and the local model server

- Python 3.10 or newer. The floor is deliberate: macOS 12 Monterey's system Python 3.9 cannot run the server, so install a newer Python there first. How to confirm the package still works with AGIW Suite and Nisi on the M5, the Windows PC, and Monterey is in [docs/three-machine-readiness.md](docs/three-machine-readiness.md).
- Node.js 22 or newer on the `PATH` of whatever starts `agiw-mcp`, when you use Nisi.
- A local chat server that supports `response_format: {"type": "json_schema"}`, listening on loopback HTTP only.
- Two different model IDs. By default, both must appear in `GET <model_base_url>/models`. If `reviewer_base_url` is set, the author must appear in the author server's list and the reviewer in the reviewer server's list. Nisi refuses a response whose `model` field differs.

When configured, `reasoning_effort` (`none`, `low`, `medium` or `high`) is sent on Nisi chat requests. It is omitted by default. If a model returns an answer only in `reasoning_content` with empty or missing `content`, agiw-mcp refuses it with `MODEL_ANSWER_IN_REASONING`; try setting `reasoning_effort` to `"none"` or `AGIW_MCP_REASONING_EFFORT=none`, then retry.

### Configuration file and environment variables

| OS | Config directory |
|---|---|
| macOS | `~/Library/Application Support/agiw-mcp` |
| Linux | `$XDG_CONFIG_HOME/agiw-mcp`, or `~/.config/agiw-mcp` |
| Windows | `%APPDATA%\agiw-mcp` |

`AGIW_MCP_CONFIG_DIR` overrides that directory and must be an absolute path.

`config.json` is optional. Unknown keys are refused. Omit the file or use an empty JSON object (`{}`) for defaults. A zero-byte or whitespace-only file is invalid.

```json
{
  "model_base_url": "http://127.0.0.1:1234/v1",
  "author_model": "your-author-model-id",
  "reviewer_model": "your-reviewer-model-id"
}
```

Other keys: `reviewer_base_url` (optional, same loopback rule; otherwise the reviewer uses `model_base_url`), `keychain_service` (default `agiw-mcp`), `keychain_account` (default `typesafe`), `jev_model` (default `jev-1.14.0`; `jev-latest` is also accepted and skips the check that the served model matches the configured one), `max_output_tokens` (default 4096), `reasoning_effort` (unset), `require_ticket` (default false), `allow_unsandboxed_nisi` (default false), `nisi_activity_log` (default false) and `check_python` (unset). `require_ticket: true` makes `agiw_nisi_run` refuse a request that has no claim ticket.

`check_python` is an optional absolute path to the Python interpreter used only for Nisi's Python syntax check. It must be a string of 1 to 1024 characters with no C0, DEL, or C1 control characters. Omit it to keep using the Python interpreter that runs agiw-mcp. `null` is invalid. The interpreter is probed for a strict `X.Y.Z` version after ticket admission and before temporary-directory creation, using fixed `-I -S -B` flags and a 3 second limit. The probe imposes no minimum Python version. A failed probe returns `CHECK_PYTHON_UNAVAILABLE` with a fixed message that does not include the path; a ticketed request releases its ticket. `agiw_status` includes `checkPython` with `path` in display form and `version`. When configured, readiness adds `syntax_python` after the Nisi check. The selected version is included in `pythonCheckerVersion` and the input fingerprint; the interpreter path is not part of the fingerprint. The path is not an environment override or a tool argument. Older builds reject this key as `CONFIG_INVALID`; remove it before downgrading.

`allow_unsandboxed_nisi: true` lets `agiw_nisi_run` start on a Node whose `node --help` lists neither `--permission` nor `--experimental-permission`. Such a run has no file-access limit and reports `sandbox: "none"`. With the default, it is refused with `NODE_SANDBOX_UNAVAILABLE`. The key is read only from `config.json`: no environment variable sets it, and it is not a tool argument. The environment still chooses which `config.json` is read, through `AGIW_MCP_CONFIG_DIR` or the per-OS variables in the table above, so whoever sets the server's launch environment (for example the `env` block of an MCP client file) can select a file that sets it. A build from before this key existed refuses a `config.json` that contains it (`CONFIG_INVALID`); remove the key before going back to such a build.

`nisi_activity_log: true` turns on `nisi-activity.jsonl` in the config directory: it attempts to append one line for each `agiw_nisi_run` call that passes input validation, with the time, the outcome (the report outcome or the refusal code), the input and candidate fingerprints (or null), the repair count (or null), the sandbox label (or null), whether a ticket was used, the Nisi version and the elapsed milliseconds. It never holds task text, file contents, paths, ticket ids or owners, model ids, endpoints or keys. It is off by default, is read only from `config.json` (no environment variable, no tool argument), is created with mode 0600 on macOS and Linux, refuses a symlinked config directory or a symlinked, hard-linked or non-regular log, and is rotated to `nisi-activity.jsonl.1` above 1 MiB. Existing directory permissions are preserved. Rotation and append share a bounded exclusive lock (`flock` on macOS and Linux, so a killed writer does not block later records); contention, a write failure, or the `nisi-activity.jsonl.damaged` marker left by a failed rollback skips the record without failing the run and prints one fixed line to stderr. Delete the marker after inspecting the log to resume. Invalid repair counts and sandbox labels are recorded as null. The current log and one previous log are retained; an ordinary later rotation replaces the older backup. See the lock recovery and platform limits in SECURITY.md. Nothing in this server reads it back or shows it. The input fingerprint is a hash over the request, so someone who can read the file and guess the exact inputs can confirm the guess. See [SECURITY.md](SECURITY.md#local-records). A build from before this key existed refuses a `config.json` that contains it (`CONFIG_INVALID`); remove the key before going back to such a build.

On main, use `agiw-mcp config show` to print the effective configuration, including environment overrides, or `agiw-mcp config path` to print the config file location. `agiw-mcp config set KEY VALUE` edits only `author_model`, `reviewer_model`, `model_base_url`, and `reviewer_base_url`; use an empty value or `null` to unset either model ID or the reviewer URL. Security settings and other keys must be edited directly in `config.json`.

Environment variables override the file: `AGIW_MCP_BASE_URL` (or `AGIW_MCP_MODEL_BASE_URL` when `AGIW_MCP_BASE_URL` is unset or empty), `AGIW_MCP_AUTHOR_MODEL`, `AGIW_MCP_REVIEWER_MODEL`, `AGIW_MCP_REVIEWER_BASE_URL`, `AGIW_MCP_REASONING_EFFORT`. The other keys have no environment variable. The default model URL is `http://127.0.0.1:1234/v1`.

### Jev key and consent

The key is never stored in a plain file. Lookup order:

1. `TYPESAFE_API_KEY` in the environment of the process that starts the server.
2. macOS Keychain. The server looks up service `agiw-mcp` and account `typesafe` (or the configured names). Type the key at the prompt:

   ```bash
   security add-generic-password -s agiw-mcp -a typesafe -w
   ```

3. Linux Secret Service. Type the key at the prompt:

   ```bash
   secret-tool store --label='agiw-mcp TypeSafe' service agiw-mcp account typesafe
   ```

   On Windows, use `TYPESAFE_API_KEY`.

```bash
agiw-mcp consent show
agiw-mcp consent grant
agiw-mcp consent revoke
```

`show` prints the disclosure and whether consent is recorded. `grant` requires a terminal. The confirmation is the two words "I agree": outer whitespace and one layer of straight quotes are stripped, then trailing periods, then it is compared case-insensitively. Extra words are refused. A non-interactive stdin is refused and records nothing. Consent is tied to a hash of the disclosure, so a changed disclosure asks again. Details: [SECURITY.md](SECURITY.md). In the disclosure's question list, "noul" marks a question Jev answers with the probability that the "true" criterion holds, and "score" marks a question Jev answers with a position on the listed levels, with the last level the most concerning.

### Client setup

Point the client at the `agiw-mcp` executable, with no arguments. If the client cannot find it, use the absolute path from `command -v agiw-mcp`. A desktop app often does not inherit a shell `PATH`, so that absolute path is the reliable `command` there. `node` has to be on the same `PATH` the client gives the server.

Model ids can live in `config.json` or in the client's environment. Do not put a TypeSafe API key in a config file that you commit. For Jev, set `TYPESAFE_API_KEY` in that client's environment, or use the keychain commands above.

**Claude Code**

```bash
claude mcp add agiw -- agiw-mcp
```

With the model settings in the environment (`-e` and `--env` are the same flag; put them after the name and before `--`):

```bash
claude mcp add agiw -e AGIW_MCP_AUTHOR_MODEL=your-author-model-id \
  -e AGIW_MCP_REVIEWER_MODEL=your-reviewer-model-id -- agiw-mcp
```

Remove it with `claude mcp remove agiw`.

**Claude Desktop**

Settings, Developer, Edit Config opens `claude_desktop_config.json`. The current [MCP local-server guide](https://modelcontextprotocol.io/docs/develop/connect-local-servers) lists these paths:

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

The 2025-11-25 snapshot of that guide lists macOS and Windows only. Edit Config still opens the file.

Quit Claude Desktop completely and start it again after saving. Closing the window leaves the process running.

```json
{
  "mcpServers": {
    "agiw": {
      "command": "agiw-mcp",
      "args": [],
      "env": {
        "AGIW_MCP_AUTHOR_MODEL": "your-author-model-id",
        "AGIW_MCP_REVIEWER_MODEL": "your-reviewer-model-id"
      }
    }
  }
}
```

**Cursor**

Project config is `.cursor/mcp.json`. Config for every project on the machine is `~/.cursor/mcp.json`. When both name `agiw`, Cursor uses the project entry. The stdio fields in Cursor's MCP docs include `type`; this snippet sets it to `stdio`. Save the file and restart Cursor.

```json
{
  "mcpServers": {
    "agiw": {
      "type": "stdio",
      "command": "agiw-mcp",
      "args": [],
      "env": {
        "AGIW_MCP_AUTHOR_MODEL": "your-author-model-id",
        "AGIW_MCP_REVIEWER_MODEL": "your-reviewer-model-id"
      }
    }
  }
}
```

**Factory**

`droid mcp add` writes `~/.factory/mcp.json`. `--type` defaults to `stdio`. A project copy is `.factory/mcp.json`.

```bash
droid mcp add agiw agiw-mcp
```

```json
{
  "mcpServers": {
    "agiw": { "type": "stdio", "command": "agiw-mcp", "args": [] }
  }
}
```

**OpenCode.** Current config puts each server under `mcp.servers` in `opencode.json` or `opencode.jsonc`. `type` is `local` and `command` is an array. `codemode` defaults to true; `false` leaves these six tools on the native tool list. `protocol` defaults to `legacy`, which uses `initialize` through `2025-11-25`. A modern client that sends `params._meta` with the `io.modelcontextprotocol/protocolVersion` key is answered as protocol `2026-07-28` by the same process.

```bash
opencode mcp add agiw -- agiw-mcp
```

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "agiw": {
        "type": "local",
        "command": ["agiw-mcp"],
        "codemode": false
      }
    }
  }
}
```

Model ids from the process environment use `environment` and `{env:NAME}`:

```json
"environment": {
  "AGIW_MCP_AUTHOR_MODEL": "{env:AGIW_MCP_AUTHOR_MODEL}",
  "AGIW_MCP_REVIEWER_MODEL": "{env:AGIW_MCP_REVIEWER_MODEL}"
}
```

This repository's tests do not start Claude Desktop, Cursor, Claude Code, Factory or OpenCode.

### Nisi arguments and limits

`agiw_nisi_run` takes `task` (required), `files` (`{path, content}`), `new_files`, `acceptance_criteria`, `assertions` (`{path, contains}` or `{path, not_contains}`), `repair_budget` (0 to 3, default 1), `timeout_seconds` (30 to 1800, default 600) and an optional `ticket`.

Paths are relative, at most 256 characters, with parts of at most 128. A part starts with a letter, digit or `_@+-`, optionally after one dot, and may then contain letters, digits or `._@+-`. Empty, `.` and `..` parts, trailing-dot parts, and Windows device names are refused.

`files` and `new_files` each allow 64 entries. Supplied contents are limited to 256 KiB per file and 512 KiB in total, as UTF-8. Proposed contents have a separate 2 MiB total. Static checks compile Python with `compile` (no execution), parse JavaScript with `node --check`, and parse JSON. Other extensions report `NOT_SUPPORTED` and do not fail that stage. Python syntax uses `check_python` when configured, otherwise the interpreter running agiw-mcp.

The host HTTP transport limits each model response body to 8 MiB while receiving it. If the next chunk would exceed that limit, it aborts the request and refuses the response with `LOCAL_CHAT_RESPONSE_TOO_LARGE`.

A `ticket` is `{ticketId, claimState, writeScope, owner}`. Only `Granted` or `Active` is admitted. Every path must lie inside `writeScope`. Overlapping scopes with an already admitted ticket are refused before Node starts. Scopes compare case-insensitively and under Unicode normalization. The ticket is released when the run ends. On Windows every ticket is refused and the ticket directory is not touched. Admission state lives in `tickets/` under the config directory, or in `AGIW_MCP_TICKET_DIR` (an absolute path). Lock recovery after a crash is described in [SECURITY.md](SECURITY.md).

The runner is started with Node's permission model, with file reads and writes limited to the run's temporary directory. If `node --help` lists no permission flag, the run is refused with `NODE_SANDBOX_UNAVAILABLE` unless `allow_unsandboxed_nisi` is true. The Node checks (`node --version`, then `node --help`) run after ticket checks and ticket admission and before the temporary directory is created. A refusal from either check leaves no temporary directory. A ticketed run refused this way has created its ticket lock files and removes them before returning. `agiw_status` reports `node.sandbox` as `"node-permission"`, `"none"`, or `null` when Node is missing, older than 22, or the check failed. `agiw_readiness` fails its `node` check when the value is `"none"` and the key is false, or when the check failed.

During a Nisi run, ping and cancellation are handled while up to 16 other messages wait. Cancelling the active request or closing stdin stops the runner and suppresses its reply. SIGTERM and SIGHUP also clean up.

`taskFingerprint` is Nisi's task-record hash and excludes the supplied text. `inputFingerprint` binds the host request's task, file contents, assertions, model and check options, and the Python checker version, but not the configured interpreter path. `requestSha256` hashes the body passed to fetch. A null transport hash means fetch was not called.

### Uninstall

```bash
pipx uninstall agiw-mcp
uv tool uninstall agiw-mcp
```

Then delete the config directory if you want the local state gone, and delete the Keychain or Secret Service item if you created one.

```bash
security delete-generic-password -s agiw-mcp -a typesafe
secret-tool clear service agiw-mcp account typesafe
```

Remove the server from the MCP client yourself. The client name in the examples above is `agiw`.

## Development

From a checkout, with Python 3.10+ and, for the Nisi tests that need it, Node 22+:

```bash
python3 scripts/scrub_check.py
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```

A passing test run ends with `OK`. CI also runs `python -m compileall -q src`, `ruff check src tests scripts`, and `ruff format --check src tests scripts` (Ruff 0.17.4; see [docs/python-style.md](docs/python-style.md)).

The tests do not use the network. Model and Jev calls are fakes on 127.0.0.1, test mode refuses other URLs, and a socket guard blocks anything else. Without Node 22+, a fake runner covers the Python side. Binding those fakes needs permission to bind a local port.

After `agiw-mcp` is on `PATH`:

```bash
python3 scripts/stdio_handshake.py agiw-mcp
```

## Security and license

What is sent, consent, the Nisi sandbox and how to report a vulnerability: [SECURITY.md](SECURITY.md).

Apache-2.0. [LICENSE](LICENSE), [NOTICE](NOTICE), [PROVENANCE.md](PROVENANCE.md). The vendored Nisi v0.3.3 package keeps its own LICENSE and manifest in `src/agiw_mcp/vendor/nisi/`.

This project is not published to npm or PyPI. Use the [agiw-mcp GitHub repository](https://github.com/louiscalata/agiw-mcp); verify the owner before installing packages with a matching name.

Issues and focused pull requests: [CONTRIBUTING.md](CONTRIBUTING.md). Maintained by Louis Calata, [fortheloveof.studio](https://fortheloveof.studio).
