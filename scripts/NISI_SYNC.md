# Sync Nisi

`scripts/vendor-sync.py` is copied byte for byte from `louiscalata/nisi` at `scripts/vendor-sync.py`. [PROVENANCE.md](../PROVENANCE.md) records the exact script and guide blobs from [Nisi PR #133](https://github.com/louiscalata/nisi/pull/133). See the [Nisi consumption guide](https://github.com/louiscalata/nisi/blob/main/docs/consuming.md).

Run from the repository root. To bump, pass the new release tag and update `NISI_VERSION` and `MANIFEST_SHA256` in `src/agiw_mcp/nisi.py`, the release record in `PROVENANCE.md`, and any assertions tied to the old pin. Merge the matching Nisi bundle into AGIW Suite's `main` first. MCP's `suite-compat` job checks that branch against the MCP runtime pin.

```sh
python3 scripts/vendor-sync.py sync --tag v0.3.2 --dest src/agiw_mcp/vendor/nisi
python3 scripts/vendor-sync.py check --dest src/agiw_mcp/vendor/nisi
PYTHONPATH=src python3 -B -c 'from agiw_mcp.nisi import verify_vendor; verify_vendor()'
```

If a sync leaves `src/agiw_mcp/vendor/nisi.sync/`, confirm that no sync is still running for this destination. Run the script's `check` on `src/agiw_mcp/vendor/nisi`. If it passes, keep the destination in place. If it is missing or fails verification, run `check --dest src/agiw_mcp/vendor/nisi.sync/previous`. Once the backup passes, move any existing destination to an unused path and move `previous/` back to `nisi/`. This restores the local v0.3.2 manifest. If neither tree passes, inspect both before retrying. Move any remaining `nisi.sync/` aside and rerun sync. Keep the moved directories until both offline checks pass.
