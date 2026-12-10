# Contributing

Issues and small pull requests are welcome. This repository has merged both. Keep a change focused: one problem, the code that fixes it, and the check that shows it.

## Reports

Open a [GitHub issue](https://github.com/louiscalata/agiw-mcp/issues) for a bug or for a README claim the code does not support. Include the command you ran, the exit code, and the JSON or text the program printed. Include the git revision (the package version stays `0.3.0` for every commit since the tag, and from a Git checkout `agiw-mcp --version` appends the short revision).

Do not include API keys, tokens, private host names, or machine addresses. A refusal code and the input shape are enough. If the report is a vulnerability, use the private advisory path in [SECURITY.md](SECURITY.md) instead of a public issue.

## Changes

Branch from `main`. Do not commit secrets. Do not tag, publish a release, or bump the version past `0.3.0` unless the maintainer has assigned that release. The version string alone does not identify unreleased commits.

From a checkout:

```bash
python3 scripts/scrub_check.py
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
python3 -m compileall -q src
```

CI also runs Ruff 0.17.4, pinned: `ruff check src tests scripts` and `ruff format --check src tests scripts`. The rules and layout are in [docs/python-style.md](docs/python-style.md) and `pyproject.toml`. CI also installs the built wheel and sdist outside the checkout. The tests do not use the network: model and Jev calls are local fakes, and a socket guard blocks anything else. Node 22 or newer runs the real Nisi runner; without it, a fake runner covers the Python side.

The Python boundary fuzz test runs during normal unit test discovery. It uses seed `113` and runs 64 iterations in a child process with a 15-second deadline. Set `AGIW_MCP_FUZZ_SEED` to replay a seed and `AGIW_MCP_FUZZ_ITERATIONS` to widen a local run within the same deadline.

```bash
AGIW_MCP_FUZZ_SEED=113 AGIW_MCP_FUZZ_ITERATIONS=256 \
  python3 -B scripts/run_unittest.py discover -s tests -p test_fuzz_boundaries.py -v
```

A pull request that changes install or the MCP entry point should say which install command was run and what `agiw-mcp --version` and the stdio handshake printed. `python3 scripts/stdio_handshake.py agiw-mcp` does that handshake once the command is on `PATH`.

Windows CI runs Python 3.12 and Node.js 22. Ticket admission is refused on Windows, and its admission tests are skipped there. Describe that limitation when a change touches tickets.

Apache-2.0. A contribution is under that license. Third-party material needs its origin and the attribution it requires. See [PROVENANCE.md](PROVENANCE.md) for the files copied from AGIW Suite and Nisi.
