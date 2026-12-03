# Provenance

Every file in this repository was written for AGIW MCP, except the files listed
below. `LICENSE` was copied byte-for-byte from the public AGIW Suite repository
(https://github.com/louiscalata/agiw-suite), branch `edition-parity`, at commit
`5d52621` (2026-10-19). That branch is no longer published. That `LICENSE` is
byte-identical in AGIW Suite's `v1.0.0` tag (commit
`8bb7de71491e23c4d1409a807549fbb5b2c15b1e`) and on its `main` branch. Each
listed file is licensed under Apache-2.0 (SPDX: `Apache-2.0`) by the same
copyright holder, Louis Calata.

| File in this repository | Copy path in agiw-suite | SPDX | SHA-256 |
|---|---|---|---|
| `LICENSE` | `LICENSE` | Apache-2.0 | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` |

The vendored Nisi files come from the public Nisi v0.3.3 release
(https://github.com/louiscalata/nisi/releases/tag/v0.3.3, source commit
`b69bfee2e16dced125f20f82cf68d78847234e8f`), as pinned by
`src/agiw_mcp/vendor/nisi/manifest.json`. agiw-mcp checks the SHA-256 of that
manifest (`c8ba60a712c86a08003226d3bb8da07f3ae46fb4838fa58573b7826c55eb470b`)
and of every listed file before each run. MCP syncs directly from the pinned
GitHub release. Suite pins the same release independently, and CI checks that
the manifest pins agree.

| File in this repository | Original copy path in agiw-suite | SPDX | SHA-256 |
|---|---|---|---|
| `src/agiw_mcp/vendor/nisi/manifest.json` | `vendor/nisi/manifest.json` | Apache-2.0 | `c8ba60a712c86a08003226d3bb8da07f3ae46fb4838fa58573b7826c55eb470b` |
| `src/agiw_mcp/vendor/nisi/package/LICENSE` | `vendor/nisi/package/LICENSE` | Apache-2.0 | `c95bae1d1ce0235ecccd3560b772ec1efb97f348a79f0fbe0a634f0c2ccefe2c` |
| `src/agiw_mcp/vendor/nisi/package/README.md` | `vendor/nisi/package/README.md` | Apache-2.0 | `4a71deb8e5076d3c6d3a1e1e03aa913d0a980898f2807d5ecae68db03be533e5` |
| `src/agiw_mcp/vendor/nisi/package/adapters/apple-foundation-models.mjs` | `vendor/nisi/package/adapters/apple-foundation-models.mjs` | Apache-2.0 | `311f4898c31b4e0693093361fc19c344086c1f24946909fe134c14d37e25d080` |
| `src/agiw_mcp/vendor/nisi/package/adapters/jev-advisor.mjs` | `vendor/nisi/package/adapters/jev-advisor.mjs` | Apache-2.0 | `7b5e53f44d0f4d76b2ceaac6313cf8cb5ec07d1760c4f28fce6ee4f25aae322a` |
| `src/agiw_mcp/vendor/nisi/package/adapters/jev-client.mjs` | `vendor/nisi/package/adapters/jev-client.mjs` | Apache-2.0 | `3d2be17d5f2e0735c20a199e2bd3a568bf8e6fada7617a0e1fd7a7553363e1a1` |
| `src/agiw_mcp/vendor/nisi/package/adapters/local-chat.mjs` | `vendor/nisi/package/adapters/local-chat.mjs` | Apache-2.0 | `5358859ce4fc3792e01e2eca9882fe252dc5cee02531d5b10a09e0c064afeb58` |
| `src/agiw_mcp/vendor/nisi/package/bin/nisi.mjs` | `vendor/nisi/package/bin/nisi.mjs` | Apache-2.0 | `43fb6d56c7be8884892595b5487e052a24a60504514d27da425553611590713d` |
| `src/agiw_mcp/vendor/nisi/package/canonical/canonical-json-v1.mjs` | `vendor/nisi/package/canonical/canonical-json-v1.mjs` | Apache-2.0 | `d65d136c7507066db0986233a2cf9305385d4e56168fa47224afd7e5c7db1c17` |
| `src/agiw_mcp/vendor/nisi/package/examples/local-model-workflow.mjs` | `vendor/nisi/package/examples/local-model-workflow.mjs` | Apache-2.0 | `33ba846634b4e4baa76bd7fdee036681c798a2408c5fb52d8ec213de4bdb4d15` |
| `src/agiw_mcp/vendor/nisi/package/examples/workflow.mjs` | `vendor/nisi/package/examples/workflow.mjs` | Apache-2.0 | `dafeb258a4c326d89deaf4ba4724803a0cb548ffe69ac9ea4d514009df617921` |
| `src/agiw_mcp/vendor/nisi/package/gate/afm-content-executor.mjs` | `vendor/nisi/package/gate/afm-content-executor.mjs` | Apache-2.0 | `1dae163fd100c6bfd3ecb5316ac2b108905670123b9e6283edbe859f9e87c487` |
| `src/agiw_mcp/vendor/nisi/package/gate/content-consent.mjs` | `vendor/nisi/package/gate/content-consent.mjs` | Apache-2.0 | `a21eec3613119432400dc78d921e2ea89a7e1757408e219ccf997387844f73cf` |
| `src/agiw_mcp/vendor/nisi/package/history/run-journal-anchor-v1.mjs` | `vendor/nisi/package/history/run-journal-anchor-v1.mjs` | Apache-2.0 | `8de749329576e6fcdaffc5a41c3517301efc50f15330aeca8f47ef16bea80a2d` |
| `src/agiw_mcp/vendor/nisi/package/history/run-journal-store-v1.mjs` | `vendor/nisi/package/history/run-journal-store-v1.mjs` | Apache-2.0 | `9d3e9345a870670fbdccdb382c6186d80584143938e4d7aa606533aaaf37372b` |
| `src/agiw_mcp/vendor/nisi/package/history/run-journal-v1.mjs` | `vendor/nisi/package/history/run-journal-v1.mjs` | Apache-2.0 | `ab42c009769f9c5c071146bf17f342ddb3ddd1513c9a552f0a95c7ede2ccf0d8` |
| `src/agiw_mcp/vendor/nisi/package/history/validate-data.mjs` | `vendor/nisi/package/history/validate-data.mjs` | Apache-2.0 | `bd526cfb0c95448e9d7f695e3b3de4e5d7f8f99a35866830d682215d03e67003` |
| `src/agiw_mcp/vendor/nisi/package/index.mjs` | `vendor/nisi/package/index.mjs` | Apache-2.0 | `066c90d65209854cd6aeb838924ce28dca90d7dc75d0cd533d17fbba8e1c3db7` |
| `src/agiw_mcp/vendor/nisi/package/package.json` | `vendor/nisi/package/package.json` | Apache-2.0 | `8614c5180233f64c6f388142c2f6f0e0b3fad4c8b97f530a8995c18d57435cbc` |
| `src/agiw_mcp/vendor/nisi/package/policy/file-access.mjs` | `vendor/nisi/package/policy/file-access.mjs` | Apache-2.0 | `92f9f60220e1869ad0d6571ae2b5a8ddc9259b2463c4cf617d4cecee6eacc1d3` |
| `src/agiw_mcp/vendor/nisi/package/serialization/canonical-json-v1.mjs` | `vendor/nisi/package/serialization/canonical-json-v1.mjs` | Apache-2.0 | `1e5eb6222da2c7baae3cd45a5077ccc1e8ae25b5bc184646d9e55170dec53625` |
| `src/agiw_mcp/vendor/nisi/package/workflow/contracts.mjs` | `vendor/nisi/package/workflow/contracts.mjs` | Apache-2.0 | `2d9dce91f3d97f440d3f0cc83eb027f469df6ea6f7b7356475e7b6eed5a12c1d` |
| `src/agiw_mcp/vendor/nisi/package/workflow/engine.mjs` | `vendor/nisi/package/workflow/engine.mjs` | Apache-2.0 | `5132fbf8f04c8faa9f73258f45b018ea7478dbc4ead356faa7f0e578eb628907` |

The sync script and its guide come from Nisi PR #133, merged as
[`ed3c10a`](https://github.com/louiscalata/nisi/commit/ed3c10a978f1010f92ae03bdd16bd0bde15c922a).
The exact source is [`scripts/vendor-sync.py`](https://github.com/louiscalata/nisi/blob/ed3c10a978f1010f92ae03bdd16bd0bde15c922a/scripts/vendor-sync.py).
Its Git blob (`3ab6f9671dd2760994e3d2ed9dd5df475fb3e1cc`) and SHA-256 below
were verified against that commit. The updated `docs/consuming.md` has Git
blob `8227d0a90e1fee3c404e38b0e3868861eec061fd`.

| File in this repository | Source path in louiscalata/nisi | SPDX | Git blob | SHA-256 |
|---|---|---|---|---|
| `scripts/vendor-sync.py` | `scripts/vendor-sync.py` | Apache-2.0 | `3ab6f9671dd2760994e3d2ed9dd5df475fb3e1cc` | `012f80e37f15416c0a9150b1ef2daf8636234947dc61089f767998586ea361b7` |

## Referenced, not copied

These sources were read to match existing behavior. No text or code from them
is included; the corresponding modules here are new implementations.

- agiw-suite `nisi_v02.py` and `bundle_nisi.py` (bounded child processes,
  manifest verification): see `src/agiw_mcp/nisi.py`.
- agiw-suite `jev_connection.py` and `JevKeychain.swift` (Keychain item
  convention, consent wording): see `src/agiw_mcp/keys.py` and
  `src/agiw_mcp/consent.py`.
- The Jev request shape (`POST /v1/systemone`, `model`, `state`, `questions`,
  `noul` and `score` answers) and the topics of the fixed pre/post questions
  come from the owner's own tooling; the questions in
  `src/agiw_mcp/questions.py` are reworded.
- Nisi's public documentation (workflow API, local model adapters).

`NOTICE` is new; it is not a copy of agiw-suite's NOTICE.
