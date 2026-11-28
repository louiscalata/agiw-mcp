# Sync Nisi

`scripts/vendor-sync.py` is copied byte for byte from `louiscalata/nisi` at `scripts/vendor-sync.py`. The supported workflow is in the [Nisi consumption guide](https://github.com/louiscalata/nisi/blob/main/docs/consuming.md).

Run from the repository root. To bump, pass the new release tag and update `NISI_VERSION`, `MANIFEST_SHA256`, and any version assertions tied to the old pin.

```sh
python3 scripts/vendor-sync.py sync --tag v0.3.2 --dest src/agiw_mcp/vendor/nisi
python3 scripts/vendor-sync.py check --dest src/agiw_mcp/vendor/nisi
```
