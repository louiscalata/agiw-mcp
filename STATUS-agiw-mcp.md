# AGIW MCP prose pass

- PR: https://github.com/louiscalata/agiw-mcp/pull/118, merged as `ef1ca00`.
- Branch: `deslop/prose`, commit `5228102`.
- Files changed: `AGENTS.md`, `README.md`, `roadmap.md`.
- Markdown em dashes: 6 before, 0 after (tracked prose Markdown, excluding changelog and vendored content).
- Changes: replaced repository-map em dashes with colons, changed a dated roadmap heading to parentheses, removed “now” from a time-relative roadmap statement, and made the README changelog reference explicit to `v0.2.0`.
- Validation recorded by the original pass: scrub check, compileall, Ruff check, and Ruff format check passed. Its unit-test run reported 1,613 cases with 26 failures and 3 errors both before and after; these were reported as pre-existing. Validation on this follow-up PR: scrub check, compileall, Ruff check and format check passed; all 1,628 unit tests passed.
- The original pass did not obtain two independent review-lane results; its status entry reported the available lane limitations at that time.

## Astra review follow-up

- Astra flagged the old “open, not merged” PR status and “Fresh HTTPS clone” description. The PR is merged as `ef1ca00`; the checkout description was undated and has been removed.
- Astra asked whether “Changes since `v0.2.0`” changed the README baseline. `CHANGELOG.md` has an Unreleased section after the `v0.2.0` entry and its Unreleased compare link starts at `v0.2.0`, so the explicit baseline is accurate. Searches found no tests, docs, evidence, or goldens asserting the former “previous tag” wording.
- Astra noted that roadmap “now” may express a technical condition. The sentence still states the same path-check behavior and the boundary remains documented in `SECURITY.md`; “now” was temporal and is not needed to preserve that fact.
