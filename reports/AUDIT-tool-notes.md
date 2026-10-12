# AUDIT tool notes (measured, 7 Oct 2026)

`tools/audit/audit.py` (stdlib only + `lipo/otool/codesign/file`) audits the
bundle read-only; JSON goes to `$RW_WORK/rw-audit/`
(never the repo — `.gitignore` drops `reports/*.json`). Executable resolved
via `CFBundleExecutable`. All facts carry `"label": "measured"`.

## Real output (run just now)

- **Native: 7 Mach-O, all fat arm64+x86_64.** `UnityPlayer.dylib` macOS
  (minos 11.0 arm64 / 10.13 x86_64, sdk 11.1, 27 linked libs);
  `libmonobdwgc-2.0`, `libmono-native`, `libMonoPosixHelper`,
  main exe (macOS 11.0), `lib_burst_generated.bundle`;
  `libsteam_api.dylib` is macOS minos/sdk **27.0** (newest toolchain).
- **Managed: 103 DLLs, all CLR.** Pure-python PE→metadata reader names all
  (e.g. `Assembly-CSharp 1.6.9676.17924` 15 MB, `mscorlib 4.0.0.0`).
- **Content roots (7):** Core 683 files/116 MB (Defs+xml+languages only);
  Royalty/Ideology/Biotech/Anomaly/Odyssey 54–116 MB each with one
  `resources_<dlc>` AssetBundle (20–77 MB); PlayerData 118 files/391 MB with
  10 serialized files (Unity **2022.3.35f1** in headers;
  `resources.assets.resS` 254 MB, `resources.resource` 103 MB).
- **Baseline:** `Version.txt` = `1.6.4871 rev595`; ad-hoc signature;
  `boot.config` build-guid `fe0a56d9…`; 17 Info.plist keys.
- **Hashes:** 2050 files sha256; nothing skipped (no escaping symlinks).

## Verification

`python3 tools/audit/test_audit.py` → `SMOKE OK` (arch list, Unity version,
dylib platform, Assembly-CSharp CLR, idempotency). Two bugs found and fixed
by running: dict-iteration unpack, and a section-header offset (+8→+12) that
broke the .NET metadata reader. Bundle untouched (mtimes intact).
