# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The latest published tag is `v0.3.0`. Later commits on main stay version `0.3.0`
until a new release is assigned. Entries under Unreleased are not a new release.

## [Unreleased]

### Changed

- The default Jev model is `jev-1.16.0`, the same pin as AGIW Suite. A `jev_model` set in `config.json` is unchanged.

### Fixed

- When the request queue is full, a batch array sent on a protocol version without batches gets the usual `Batch requests are not supported` error. It used to get no reply.

## [0.3.0] - 2026-12-10

### Added

- Report the short Git revision in `agiw_status` and `agiw-mcp status`, and append it to `agiw-mcp --version`, when run from a Git checkout. Commands remain usable without Git metadata; status reports a null revision and `--version` prints only the package version (#128).
- Add `agiw-mcp config show`, `path` and `set` for viewing effective configuration, finding `config.json`, and safely editing the four supported model and loopback URL settings. Security-sensitive keys remain manual-only (#125).
- Add `--help`, `-h` and `help` for commands, the configuration file location and environment overrides, and `readiness --all` to report every check (#124).
- Accept JSON-RPC batches over stdio after negotiating `2025-03-26` and honor cancellation of pending batch members (#93, #94).
- Add bounded fuzz coverage for input boundaries (#114) and a smoke test of modern MCP routing after installation (#84).

### Changed

- Update the vendored Nisi bundle from v0.3.2 to v0.3.3 (#139, #115).
- Report a checkout-specific development version in `agiw_status` for untagged commits ahead of the tags when Git metadata is available (#142).
- Require successful Nisi runner finalization before accepting a result (#85), and require complete runner stdout before accepting a Nisi report (#100).
- Reject non-string outcomes in Nisi runner reports (#117) and invalid Unicode in Nisi output (#122).
- Align Nisi input and sandbox path checks (#134) and hash the transmitted Jev request body (#132).
- Return stdio errors without duplicate diagnostics (#90), share request dispatch across MCP protocol versions (#91), and echo valid request IDs for an invalid JSON-RPC version (#92).
- Reject duplicate JSON names in consent records (#103), read one record for MCP consent status (#99), and share strict JSON decode hooks (#104).
- Small internal cleanups with no intended behavior change (#89, #105-#112).

### Fixed

- Serialize Jev activity log rotation (#87) and guard Jev activity log paths (#88).
- Recover activity JSONL tails after interrupted writes (#121).
- Close HTTP error responses in the owning worker and keep socket cleanup and worker accounting consistent (#97, #98).
- Handle invalid local model response statuses (#138).
- Handle consent CLI errors cleanly (#135).
- Ignore malformed model IDs and validate environment keys in readiness probes (#136, #133).
- Prevent blocking on FIFO ticket identity keys (#131).

### Documentation

- Document the recommended security review, the Windows contention coverage, the OPOS license direction, and the package registry status (#88, #87, #130, #141).
- Clarify the README release notes and roadmap status, the protocol roadmap status, and the prose review status record (#127, #129, #126).
- Shorten the README first-run install (#83), polish the GitHub front page (#140), and tighten prose across the project documents (#118).
- Align `NOTICE`, the roadmap and `SECURITY.md` with Nisi v0.3.3 and cleanup behavior (#144), and polish docs, config errors and sdist tests (#147).
- Drop work-log files and generalize the scrub checker (#143).

### Continuous integration

- Treat Python warnings and uncaught unittest errors as failures across the CI test jobs (#95, #96, #102).
- Fail fast on an unsupported test Python (#119) and add modern RPC validation coverage (#123).
- Run pull request checks on GitHub-hosted runners only, run the self-hosted jobs only for pushes to upstream `main`, and make tests umask- and Python 3.12-proof (#137, #145, #146).

## [0.2.0] - 2026-11-19

### Added

- Dual-era MCP. A request whose `params._meta` carries the `io.modelcontextprotocol/protocolVersion` key is answered statelessly as protocol `2026-07-28`, and `initialize` is always legacy. A request with only other `io.modelcontextprotocol/` keys, such as `related-task`, keeps its legacy frame (#71). The modern path requires `io.modelcontextprotocol/protocolVersion` as a string and `io.modelcontextprotocol/clientCapabilities` as an object (`-32602` otherwise), refuses any other version with `-32022` and `data.supported`/`data.requested`, and adds `server/discover` with `resultType`, `supportedVersions`, `capabilities`, `instructions`, `ttlMs` (`3600000`), `cacheScope` `"public"` and `_meta` server identity. Modern `tools/list` adds `resultType`, `ttlMs`, `cacheScope` and `_meta`; modern `tools/call` adds `resultType` and `_meta` and keeps `-32602` for an unknown tool; modern `ping` is `-32601`. A modern `agiw_nisi_run` takes its protocol version from that request's `_meta`, so progress carries `message` without `initialize`, and no modern request reads or changes the process version. Requests without that `_meta` keep the legacy handshake and byte-identical frames. Gaps G1 to G6, G10 and G13 of `docs/design/protocol-2026-07-28.md`.
- Optional `check_python` key in `config.json`: an absolute path to the Python interpreter that checks the syntax of Python candidates. Unset keeps the interpreter that runs agiw-mcp. The key is read only from `config.json`, is not a tool argument, and is refused as unknown by a build from before this change. After ticket admission and before the temporary directory is created, the run probes the interpreter with fixed `-I -S -B` flags and a 3 second limit and accepts only a plain `X.Y.Z` version. A failed probe refuses with `CHECK_PYTHON_UNAVAILABLE`, whose message does not contain the path, and releases an admitted ticket. `pythonCheckerVersion` in the result is the selected interpreter's version. `agiw_status` reports `checkPython`, and `agiw_readiness` adds a `syntax_python` check after `nisi` only when the key is set. The server enforces no minimum version for the selected interpreter. (#53)
- Optional progress notifications for `agiw_nisi_run`. A string or integer `_meta.progressToken` on the call requests them; a boolean or other value counts as absent, and other tools ignore the token. The server sends `notifications/progress` for the `author`, `static`, `tests` and `review` stages, each `started` and `finished`, with an increasing `progress` count from 1 and no `total`. At most 64 events are forwarded, and an event is dropped if the internal queue is full. The `message` (`<stage> attempt <n> <status>`) is sent only when the negotiated protocol is `2025-03-26` or newer. No progress is sent after cancellation or the result. A call without a valid token produces the same stdout frames as before. (#56)
- Optional `nisi_activity_log` key in `config.json`, off by default. When `true`, each `agiw_nisi_run` call that passes input validation appends one line to `nisi-activity.jsonl` in the config directory: time, outcome (report outcome or refusal code), input and candidate fingerprints, repair count, sandbox label, whether a ticket was used, Nisi version and elapsed milliseconds. No task text, file content, path, ticket id, owner, model id, endpoint or key is recorded. The key is read only from `config.json` and is not a tool argument. The file is created with mode 0600 on macOS and Linux, is never opened through a symlink or a non-regular file, rotates to `nisi-activity.jsonl.1` above 1 MiB, and a write failure never fails the run. There is no tool or command to read it. `agiw_status` reports the key. A build from before this change refuses a `config.json` that contains it (`CONFIG_INVALID`).

### Changed

- Vendored public Nisi from 0.2.0 to 0.3.2: the 22 files of the published `nisi-0.3.2.tgz` release asset, unchanged (asset SHA-256 `940752a97c79ce7e8f23ddf103b3405d8fb8397e1471f582c1df8377599a710a`, matching the release `SHA256SUMS`; tag `v0.3.2` -> commit `40f23fee7fa545544a1e5fcbcc95687c8bb97069`). `nisi.py` now pins manifest SHA-256 `53940edc65d014c163bf5e34c8243835cd3c068f860e25b5e814a20fe6aafb87`. The host runner still imports `runWorkflow` and the local-chat adapters; those export signatures are unchanged, and requests that omit `reasoningEffort` stay byte-identical to v0.2.1. Living docs, `NOTICE`, `PROVENANCE.md`, and the version-pin tests follow the new bundle. The `suite-compat` job still checks this pin against AGIW Suite `main`, so this change should land after Suite vendors the same 0.3.2 bytes.
- **Behavior change.** `agiw_nisi_run` refuses with `NODE_SANDBOX_UNAVAILABLE` when `node --help` lists neither `--permission` nor `--experimental-permission`. Previously the run proceeded without a file-access limit and reported sandbox `"none"`. Use a Node.js that lists the flag, or set `"allow_unsandboxed_nisi": true` in `config.json`. The key is read only from `config.json`. A build from before this change refuses a `config.json` that contains it. (#48)
- `agiw_status` reports `node.sandbox`. `agiw_readiness` fails the node check when Node has no permission model and `allow_unsandboxed_nisi` is false, or when `node --help` fails. (#48)

### Fixed

- `agiw_nisi_run` refuses arguments that are not an object, and refuses file paths that differ only by case or Unicode form, or where one path is a directory of another, with `INPUT_INVALID`, so two paths cannot name the same file on a case-insensitive or normalizing filesystem. (#82)
- After a clean exit on macOS and Linux, the runner's process group is signalled only if its output pipes are still open after a 1 second grace, so a finished child is never signalled and a leftover grandchild cannot stall the run. (#81)
- The opt-in Nisi activity record no longer stays blocked after a writer is killed. On macOS and Linux its lock is now a `flock` on an empty `nisi-activity.jsonl.lock` that is never removed, so the kernel releases it when the holder exits. Native Windows keeps an exclusive-create lock file that the writer removes. A failed rollback creates the marker `nisi-activity.jsonl.damaged`, and later calls skip the record while it exists. Each skipped record prints one fixed line to stderr with no request content. (#72)
- Serialize Nisi activity rotation and append with a bounded exclusive lock and re-check the size under that lock. Concurrent writers no longer rotate a freshly created log over the retained backup. Roll back short writes so the next successful entry stays valid JSONL. Refuse hard-linked logs and symlinked config directories, preserve existing directory permissions, and record malformed repair counts or sandbox labels as null instead of silently dropping the whole entry. A lock or write failure still leaves the Nisi result unchanged. The current log and one previous log remain the retention limit.
- Nisi runs work with an IPv6 loopback endpoint (`http://[::1]:<port>/...`). The host transport previously refused the bracketed hostname that Node returns. (#42)
- The host transport refuses a model response body above 8 MiB while receiving it, with `LOCAL_CHAT_RESPONSE_TOO_LARGE`, for both success and error responses. Previously the whole body was buffered before the size check. (#42)
- Configured base URLs with an empty trailing `?` or `#` are rejected as invalid configuration. (#42)
- The host runner checks the raw author and reviewer endpoint text before parsing it and refuses spellings that configuration rejects, such as `127.1`, `0x7f.1` or userinfo, with `LOCAL_CHAT_DESTINATION_REFUSED`. (#42)
- The host runner refuses author and reviewer endpoint ports outside 1-65535 with `LOCAL_CHAT_DESTINATION_REFUSED`, matching configuration. (#43)
- Ticket admission refuses a scope lock that is not a regular file, is larger than 16 KiB, or is nested too deeply to parse (`TICKET_REGISTRY_CORRUPT`), instead of blocking or failing with an internal error. (#46)
- A Jev or model-server reply that is nested too deeply to parse is refused as an invalid response instead of failing with an internal error; Jev reports `JEV_BAD_RESPONSE` and still logs the call. A deeply nested `config.json` is `CONFIG_INVALID`. A `config.json` that is not a regular file is `CONFIG_UNREADABLE` and no longer blocks the server. A deeply nested or non-regular `consent.json` reads as consent not recorded. (#52)

### Documentation

- Correct the README and SECURITY limitations found by a public review: separate author and reviewer model servers, `reasoning_effort` omitted unless set, valid empty configuration, the tagged README's consent limit, and Windows CI coverage in CONTRIBUTING. The roadmap now lists release and validation work instead of session history. (#41)
- SECURITY.md maps selected MCP security practices to this stdio server and preserves the same-user consent limit.
- `docs/release-notes/next.md` preserves historical review notes through pull request #21; it is not a complete account of current main. The package version at the `v0.2.0` release was `0.2.0`.
- `docs/release-notes/v0.2.0.md` is the release notes for `v0.2.0`, covering changes from tag `v0.1.0` through the `v0.2.0` release.
- `docs/three-machine-readiness.md` records how to confirm the package still works with AGIW Suite and Nisi on the M5, the Windows PC, and Monterey. (#78)
- The `suite-compat` check compares LICENSE text after CRLF normalization, so a Windows checkout that converts line endings still matches. (#79)
- README client setup includes Claude Desktop (`claude_desktop_config.json`) and Cursor (`.cursor/mcp.json` and `~/.cursor/mcp.json`).
- Use US spellings in the README, contributing notes, and provenance (`license`, `behavior`). The Claude Desktop section distinguishes the current guide's macOS, Windows and Linux paths from the 2025-11-25 snapshot, which lists only macOS and Windows.
- Point the OpenCode example at `mcp.servers` with `type: local` and `codemode: false`. Add the Linux `secret-tool store` command. State that OpenCode protocol `2026-07-28` is not implemented. The last statement is superseded by the dual-era entry under Added.
- The README lists the legacy `initialize` versions the server accepts: `2025-11-25`, `2025-06-18`, `2025-03-26`, and `2024-11-05`.
- `docs/design/v0.2.md` proposes the next scope of work as lanes L1 to L6, with owner decisions D1 to D5. (#47)
- The `agiw_readiness` description returned by `tools/list` now says the Node check needs a Node.js 22+ whose `node --help` lists a permission flag, or `allow_unsandboxed_nisi` set in `config.json`, and lists the checks in the order readiness runs them. SECURITY.md states that `jev-activity.jsonl` is rotated to `.1` above 1 MiB, so only the current file and one previous file are kept. (#55)
- README and SECURITY.md describe `check_python` (#53) and progress notifications (#56).

### Tests

- Python style: `docs/python-style.md` records the convention. A new `lint` CI job pins Ruff 0.17.4 and runs `ruff check` and `ruff format --check`; the unpinned Ruff step left the `distribution` job. The rule set adds `I`, `UP`, `N`, `C90`, `BLE`, `T20`, `RUF100`, and `RUF102`, with an import-order baseline for ten files. All Python files outside the vendored bundle were formatted with `ruff format`; the AST, with docstrings normalized, is unchanged, and so is the consent disclosure hash.
- The git-install CI job lists tools with MCP Inspector 2.14.0. It does not call Jev or a model.
- Windows CI runs the scrub check, compile, and unit tests on Python 3.12 and Node 22. Ticket-admission tests are skipped there because admission is refused before the ticket directory is touched.
- The trickling-server deadline test waits up to a bounded time for the client's close (EOF or reset) instead of a fixed one-second join, which failed once on a busy Windows runner. Test-only; `net.py` is unchanged. (#44)
- A test pins the SHA-256 of the consent disclosure, so an edit that would invalidate stored grants fails a test first. (#48)
- New test modules cover the reader limits (#52), `check_python` (#53), the readiness description and the Jev log rotation (#55), Nisi progress (#56), and the modern protocol path (`tests/test_rpc_modern.py`).

### Packaging

- Discover `agiw_mcp` namespace packages so a build no longer warns that the vendored Nisi directories would be ignored. The installed files are unchanged.

### README and distribution

- Rewrite the README as a landing page: pitch, the install and readiness commands that were run, how readiness, consent-gated Jev and Nisi work, and an honest status. Badges are CI, Apache-2.0 and Python 3.10+.
- Add [CONTRIBUTING.md](CONTRIBUTING.md). [SECURITY.md](SECURITY.md) was already present.
- Include `tests/support.py` and `scripts/` in the sdist. Distutils was adding `tests/test*.py` and omitting the helper those tests import. The wheel already contained the installed package.
- CI installs this commit with `uv tool install git+https://...@<sha>`, checks `--version`, and speaks MCP initialize and `tools/list`.
- CI clones AGIW Suite `main` and checks the shared Nisi bundle against the vendored v0.3.2 pin, the LICENSE bytes, and the Jev model and endpoint.

### Already on main, not in 0.1.0

- Optional `reviewer_base_url`, so the reviewer can use a second loopback server.
- Claim-ticket admission for Nisi runs. Refused on Windows before the ticket directory is touched. Overlapping scopes are refused. Locks left by a dead process can be reclaimed when the machine, age and PID checks agree.
- Compile Python candidates without executing them, and reject invalid module control flow.
- Cancel a Nisi run on request cancellation or stdin EOF. Ping stays responsive during the run. Clean up the runner, temporary directory and ticket on handled termination signals.
- Close tracked HTTP sockets on deadlines and cap outstanding HTTP workers.
- Report local readiness independently of optional Jev setup.
- Bind host inputs and the final transport body to explicit receipt hashes.
- Correct the consent disclosure. The new text has a new hash, so earlier Jev consent has to be granted again.
- Installed wheel and sdist checks, and Ruff, in CI.
- Scrub check skips a worktree's `.git` pointer file. The MCP client name in the docs is `agiw`.

## [0.1.0] - 2026-10-24

First published tag, commit `f69630a`. Local stdio MCP server: readiness for online code mode, consent-gated Jev checks, and one Nisi v0.2.0 run on file contents supplied in the request. Python 3.10 or newer. Node.js 22 or newer for Nisi. Standard library only. Apache-2.0. Not published to PyPI.

[Unreleased]: https://github.com/louiscalata/agiw-mcp/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/louiscalata/agiw-mcp/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/louiscalata/agiw-mcp/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/louiscalata/agiw-mcp/releases/tag/v0.1.0
