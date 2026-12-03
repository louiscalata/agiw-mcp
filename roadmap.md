# Roadmap

The latest release is `v0.2.0`; see [CHANGELOG.md](CHANGELOG.md) and the [v0.2.0 release notes](docs/release-notes/v0.2.0.md).

## In v0.2.0

- [x] Assign a version and publish a reviewed release containing the changes on main (`v0.2.0`, GitHub only, not PyPI).

## On main, unreleased

- [x] Report a development version and source revision in status for non-tagged checkouts.

- [x] Correct the public documentation found by the public review (#41), and the v0.1.0 release notes, repository description and homepage on GitHub.
- [x] Fix Nisi transport IPv6 loopback handling, enforce the 8 MiB response limit during receipt, and reject empty query and fragment delimiters in base URLs (#42).
- [x] Refuse runner endpoint ports outside 1-65535, matching configuration (#43).
- [x] Require a successful Node exit before accepting a Nisi report and fail closed if its temporary workspace cannot be removed (#85).
- [x] Refuse a non-regular, oversized or deeply nested ticket scope lock as `TICKET_REGISTRY_CORRUPT` (#46).
- [x] Refuse a Nisi run on a Node without a permission model unless `allow_unsandboxed_nisi` is set, and pin the consent disclosure hash in a test (lanes L1 and L2 of [docs/design/v0.2.md](docs/design/v0.2.md), #48).
- [x] Fail closed on deeply nested JSON from Jev, model servers, `config.json` and `consent.json`, and on a non-regular `config.json` or `consent.json` (#52).
- [x] Select the Python interpreter for the syntax check with the optional `check_python` key (lane L3 of [docs/design/v0.2.md](docs/design/v0.2.md), #53).
- [x] State the readiness permission-flag check in the `agiw_readiness` description and the Jev log rotation in SECURITY.md (#55).
- [x] Send optional progress notifications for `agiw_nisi_run` (lane L4 of [docs/design/v0.2.md](docs/design/v0.2.md), #56).
- [x] Harden the opt-in Nisi activity record against concurrent rotation, short writes, hard links and unsafe config directory handling; preserve a safe line for malformed nullable report metadata.
- [x] Answer protocol `2026-07-28` statelessly alongside the unchanged legacy handshake (#68): G1 to G6, G10 and G13 are implemented. G7 to G9, G11 and G12 were already met before #68. G14 to G16 are optional; G17 to G26 are optional or not applicable, as classified in [docs/design/protocol-2026-07-28.md](docs/design/protocol-2026-07-28.md). No other required gaps remain open. The modern path is taken only when `params._meta` carries the `io.modelcontextprotocol/protocolVersion` key (#71).
- [x] Vendor public Nisi 0.3.2 in place of 0.2.0, pinned by its manifest hash (#70).
- [x] Hold the opt-in Nisi activity record's lock with `flock` on POSIX systems, so a killed writer no longer blocks later records, and mark a failed rollback with `nisi-activity.jsonl.damaged` (#72). Windows has no `fcntl`; it uses an exclusive-create lock file with bounded retries, which can remain if its owner is interrupted.
- [x] Serialize Jev activity-log rotation and append across processes with a bounded lock. CI exercised ordinary Jev logging through the Windows no-`fcntl` path. The cross-process contention regression uses POSIX `flock`, so Windows contention remains `NOT_RUN`.
- [x] Refuse Jev activity-log symlink, hard-link and non-regular targets; create a missing log exclusively and verify the opened file before appending. Preserve the existing rotation threshold, JSON line shape and best-effort behavior. Regression tests cover static symlink/hard-link entries, a symlink swap before open, and a competing create after the absence check.
- [x] Test Python 3.14 in CI next to 3.10, 3.12 and 3.13 (#73).
- [ ] Resolve the two remaining public-review findings: commit metadata in published history, and the private scrub definitions listed under Deferred work. Both need an owner decision.

## Validation

CI runs unit tests on Linux, macOS and Windows. Separate jobs check built distributions and a git install. Their installed smoke exercises stateless `2026-07-28` discovery and tool listing over stdio. The git install also checks the legacy handshake and uses MCP Inspector to verify the six tool names. Windows ticket admission remains unsupported. See the [workflow](.github/workflows/ci.yml) and [README](README.md#development).

CI does not verify live TypeSafe requests or launch the supported MCP clients.

<a id="local-cleanup-pass--2026-11-21"></a>

### Local cleanup pass (2026-11-21)

- Path-guard baseline: `3360028db6a2b84154d33b830864750896c54a0d`. `_record_jev_line` refuses static symlinks and hard links and will not open a regular file that appears after the missing-path check. On POSIX, final-component opens use no-follow and nonblocking flags; the writer checks the opened type, link count, and existing-file identity before appending.
- Validation on the candidate: 1,582 unittest cases passed; `ruff check src tests scripts`, `ruff format --check src tests scripts` (59 files), `python3 -m compileall -q src`, `python3 scripts/scrub_check.py`, and `git diff --check` passed.
- Daybreak Blue reviewed the exact focused diff read-only and found no actionable issue. Claude Fable 5.1 supplied a bounded design brainstorm before editing. A Claude security review is recommended. Exact-source Claude review is `NOT_RUN`: the local sensitive-input guard rejected the prepared excerpt before model invocation and was not bypassed; this recommendation does not block the patch.
- Same-user pathname substitution races are not fully eliminated by this high-level writer. The Jev log path checks and POSIX final-component flags narrow and detect observable replacement; native Windows race behavior is not verified. SECURITY.md describes this boundary.
- The activity-log path guard is on `main` after the `v0.2.0` tag; the package version remains `0.2.0`.

## Deferred work

- Move private scrub definitions out of the public scrub checker without weakening detection; the current checks are kept until then.
- Lane L5, the local record of Nisi runs, is implemented as an opt-in `nisi_activity_log` key that is off by default; design decision D3 (on or off by default) is still open.
