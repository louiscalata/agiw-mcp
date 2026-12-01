# AGIW MCP prose pass

- PR: https://github.com/louiscalata/agiw-mcp/pull/118 (open, not merged)
- Branch: `deslop/prose`, commit `5228102`
- Fresh HTTPS clone: `prose/agiw-mcp`
- Files changed: `AGENTS.md`, `README.md`, `roadmap.md`
- Markdown em dashes: 6 before, 0 after (tracked prose Markdown, excluding changelog and vendored content)
- Changes: replaced repository-map em dashes with colons, changed a dated roadmap heading to parentheses, removed “now” from a time-relative roadmap statement, and made the README changelog reference explicit to `v0.2.0`.
- Tests/checks before and after: `scrub_check.py` passed; `compileall -q src` passed; Ruff check passed; Ruff format check passed (64 files). Unit tests ran 1,613 cases both times and reported 26 failures and 3 errors both times. Failures were pre-existing, chiefly readiness-description expectations (including `test_readiness_description_lists_checks_in_evaluation_order`, readiness/status/model failures), plus background-worker/timing and atexit-warning checks. No increase after edits.
- Review lanes: local Linux rewrite lane at `:18888` was invoked for `PROSE` and returned no applicable work; no review output. Mac mini Ollama was unavailable (`ollama` command missing); MacBook review lane endpoint was not available as a callable tool. Jev triage was unavailable.
- Skips: no source, UI, CLI, test, vendored, generated, license, or changelog edits. No code lint rewrite was applicable. No two-lane review could be completed because the review endpoints were unavailable.
