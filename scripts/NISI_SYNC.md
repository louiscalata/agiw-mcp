# Sync Nisi

`scripts/vendor-sync.py` is copied byte for byte from `louiscalata/nisi` at `scripts/vendor-sync.py`. See the [Nisi consumption guide](https://github.com/louiscalata/nisi/blob/9750bdc09c016c15c3f371f73e51194ff388fdbd/docs/consuming.md).

Run from the repository root. To bump, pass the new release tag and update `NISI_VERSION` and `MANIFEST_SHA256` in `src/agiw_mcp/nisi.py`, the release record in `PROVENANCE.md`, and any assertions tied to the old pin. Merge the matching Nisi bundle into AGIW Suite's `main` first. MCP's `suite-compat` job checks that branch against the MCP runtime pin.

```sh
python3 scripts/vendor-sync.py sync --tag v0.3.2 --dest src/agiw_mcp/vendor/nisi
python3 scripts/vendor-sync.py check --dest src/agiw_mcp/vendor/nisi
PYTHONPATH=src python3 -B -c 'from agiw_mcp.nisi import verify_vendor; verify_vendor()'
```

If a sync leaves `src/agiw_mcp/vendor/nisi.sync/`, confirm that no sync is still running for this destination. If `nisi/` is missing and `nisi.sync/previous/` exists, move `previous/` back to `nisi/`. Move the remaining `nisi.sync/` aside to an unused path and rerun sync. Keep the moved directory until both offline checks pass.
