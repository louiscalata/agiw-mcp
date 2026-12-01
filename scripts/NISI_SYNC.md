# Sync Nisi

`scripts/vendor-sync.py` is a byte-for-byte copy of Nisi's `scripts/vendor-sync.py`. [PROVENANCE.md](../PROVENANCE.md) records its source path and hashes. Nisi keeps the consumption guide at `docs/consuming.md` and the offline sync fixtures at `scripts/test_vendor_sync.py`.

Run from the repository root. Restore the committed `src/agiw_mcp/vendor/nisi/manifest.json` before retrying a v0.3.2 sync if the manifest is missing or corrupt. That release shipped without a manifest asset.

To bump, pass the new release tag and update `NISI_VERSION` and `MANIFEST_SHA256` in `src/agiw_mcp/nisi.py`, the release record in `PROVENANCE.md`, the Nisi version references in `README.md` and `AGENTS.md`, and any assertions tied to the old pin. Merge the matching Nisi bundle into AGIW Suite's `main` first. MCP's `suite-compat` job checks that branch against the MCP runtime pin.

```sh
python3 scripts/vendor-sync.py sync --tag v0.3.2 --dest src/agiw_mcp/vendor/nisi
python3 scripts/vendor-sync.py check --dest src/agiw_mcp/vendor/nisi
PYTHONPATH=src python3 -B -c 'from agiw_mcp.nisi import verify_vendor; verify_vendor()'
```

For an offline sync, append `--archive /path/to/nisi-<version>.tgz`. For the currently pinned tag, sync preserves the manifest bytes in the destination. For a new offline pin, it uses the bytes of `manifest.json` next to the archive.

A successful replacement retains the prior tree in `src/agiw_mcp/vendor/nisi.sync/previous`. Confirm that sync and any other writers have finished, run both offline checks above, and inspect the backup before clearing the workspace. Move `nisi.sync/` aside to keep the backup, or remove it once you have verified it can be discarded.

If publication fails, check both the destination and `src/agiw_mcp/vendor/nisi.sync/previous`. If the destination is missing or fails verification and the backup passes, move any existing destination aside and move `previous/` back to `nisi/`. If neither tree passes, inspect both before retrying. Move the remaining workspace aside before rerunning sync. Keep the moved directories until both offline checks pass and any writes to the old tree have been accounted for.
