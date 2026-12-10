# Maintenance status

The latest release is `v0.3.0`; see [CHANGELOG.md](CHANGELOG.md) and the
[v0.3.0 release notes](docs/release-notes/v0.3.0.md). The package version
remains `0.3.0` and `agiw-mcp --version` prints `agiw-mcp 0.3.0` (plus the short revision from a checkout) until a new
release is assigned.
`agiw_status` reports a checkout-specific development version and revision
for untagged commits when Git metadata is available.

## Current scope

AGIW MCP is a local stdio MCP server with readiness, consent-gated Jev
questions, and one Nisi workflow. The current repository includes the six
tools documented in the [README](README.md#tools). Runtime dependencies remain
empty. Nisi v0.3.3 is vendored and verified against its manifest.

## Validation

CI runs unit tests on Linux, macOS, and Windows. Separate jobs check built
distributions, a Git installation, and compatibility with AGIW Suite. Windows
ticket admission remains unsupported. CI does not verify live TypeSafe
requests or launch MCP clients. See the [workflow](.github/workflows/ci.yml)
and [README](README.md#development).
