# Sync Nisi

This copy of `scripts/vendor-sync.py` comes from the checkout for the open [Nisi PR #133](https://github.com/louiscalata/nisi/pull/133). [PROVENANCE.md](../PROVENANCE.md) records the local script and guide blob IDs. The PR contains the consumption guide at `docs/consuming.md` and the offline sync fixtures at `scripts/test_vendor_sync.py`.

Run from the repository root. To bump, pass the new release tag and update `NISI_VERSION` and `MANIFEST_SHA256` in `src/agiw_mcp/nisi.py`, the release record in `PROVENANCE.md`, and any assertions tied to the old pin. Merge the matching Nisi bundle into AGIW Suite's `main` first. MCP's `suite-compat` job checks that branch against the MCP runtime pin.

```sh
python3 scripts/vendor-sync.py sync --tag v0.3.2 --dest src/agiw_mcp/vendor/nisi
python3 scripts/vendor-sync.py check --dest src/agiw_mcp/vendor/nisi
PYTHONPATH=src python3 -B -c 'from agiw_mcp.nisi import verify_vendor; verify_vendor()'
```

If a sync leaves `src/agiw_mcp/vendor/nisi.sync/`, confirm that no sync is still running for this destination. Run the script's `check` on `src/agiw_mcp/vendor/nisi`. If it passes, keep the destination in place. If it is missing or fails verification, run `check --dest src/agiw_mcp/vendor/nisi.sync/previous`. Once the backup passes, move any existing destination to an unused path and move `previous/` back to `nisi/`. This restores the previous release and its manifest. If neither tree passes, inspect both before retrying. Move any remaining `nisi.sync/` aside and rerun sync. Keep the moved directories until both offline checks pass.
