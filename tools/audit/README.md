# tools/audit — read-only Phase 0 audit

Reproducible inventory of the owned macOS RimWorld install.
Reads **only** from the `.app` bundle; writes **only** to an output dir
(default under `$RW_WORK/rw-audit/`).
Stdlib only; shells out to `lipo`, `otool`, `codesign`, `file`.

## Usage

```sh
python3 tools/audit/audit.py "/path/RimWorldMac-nosteam.app" [-o OUTDIR]
```

The main executable is found via `CFBundleExecutable` in `Info.plist`
(no hardcoded name). Output: `native-inventory.json`,
`managed-inventory.json`, `content-inventory.json`, `mac-baseline.json`,
`hashes.json`. Every fact carries `"label": "measured"`.

Refuses to run if the output dir is inside the `.app`; exits non-zero
on missing inputs. Idempotent: re-running overwrites the same files.

Do **not** write JSON into `reports/` — `.gitignore` ignores
`reports/*.json`; use the temp-dir default.

## Smoke test

```sh
python3 tools/audit/test_audit.py
```

Runs the audit against the real bundle into a fresh temp dir and asserts:
arch list is `[arm64, x86_64]`, Unity version `2022.3.35f1`,
`UnityPlayer.dylib` platform is macOS, `Assembly-CSharp` is CLR.
