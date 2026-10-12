# Texture case fix, full pass

Script: `tools/pipeline/casefix_full.py ROOT [--apply]` (dry-run by default).

## Method
- File stems (measured): `Texture2D.m_Name` from retail `resources.assets` (paths via the
  ResourceManager container) plus the five DLC AssetBundles (`m_Container`). Container
  extensions vary (`.png`, `.psd`), so they are stripped. Staged path is lowercased and
  matched to the container path with `textures/` or `assets/data/<dlc>/textures/` removed.
  8776 distinct lowercase paths, 7 containers skipped (stem != m_Name).
- Exact-request override (inferred): Resources.Load is case-insensitive on retail, so a Def
  may spell a path differently from m_Name. If a Defs/source string requests the path
  (optionally plus `_north/_east/_south/_west` and an `m` mask suffix), that spelling wins.
  8 files affected (Defs spelling differs from m_Name).
- Directories (measured): every text node in `Data/{Core,Royalty,Ideology,Biotech,Anomaly,Odyssey}/Defs/**.xml`
  that looks like a path, plus string literals in the decompiled source; all prefixes of each
  string become directory candidates. XML beats source; mixed-case beats all-lowercase.
  7095 directory keys (6225 XML, 870 source). Two spelling ties resolved by vote count:
  `Pawn/Animal/Wild_Boar`, `Things/Projectile/Bullet_Big`.
- Apply: PNG then its `.meta`, then directories deepest first (+ dir `.meta`). Every rename goes
  via a `.casefix_tmp_*` name (safe on case-insensitive APFS), only case-only renames, asserts the
  path stays under ROOT, skips on exact-name collision. Idempotent. Name map cached in
  `/tmp/casefix_names_cache.json` (`--rebuild-map` to refresh).
- Gotcha found and fixed during testing: the first run read Defs from the wrong folder (Core
  missing), leaving `Linked/wall` unresolved. The script now exits if a Defs or source dir is missing.

## Test (measured), on a copy of probes/bootstrap/.../Textures
Copy at `$RW_WORK/rw-casefix/run2/Textures` (APFS here is case-insensitive).
- Run 1 `--apply`: **5430 files renamed, 836 dirs renamed, 0 collisions, 0 unresolved files, 11 unresolved dirs.**
- Run 2 `--apply`: 0 / 0 (no-op). 8683 PNG and 9884 .meta before and after, 0 temp files left.
- Post-check: every PNG stem equals a retail m_Name, except the 8 Defs-spelling overrides.
- `ls` of `Things/Building/Linked/` shows `Wall/` (also `Fence/`, `Fence_Blueprint/`,
  `FleshmassPiece/`, `GravshipHull/`); `Wall/` holds `Wall_Atlas_Smooth.png`, `Wall_Atlas_Bricks.png`,
  `Wall_Atlas_Planks.png` (+ .meta), matching `EndsWith("Smooth"/"Bricks"/"Planks")`.

## Unresolved directories (left as is, appear in no Def or source string)
`UI/Icons/Genes/chemicals`, `.../chemicals/alcohol`, `UI/Icons/Genes/skills`, `.../skills/animals`,
`Things/Building/Ruins/ancientrazorwire`, `Things/Pawn/Humanlike/ui`, `Things/Pawn/Nociosphere/dust`,
`Things/Building/rotstinkgeyser`, `Things/Mote/ancientexostriderremains`,
`Things/Plant/snowoverlay_toimplement`, `Things/Projectile/foam`.
These likely do not matter (probably unreferenced or reached only via full file paths), but are inferred, not tested.

## Labels
- Measured: all counts above, the Wall result, idempotency, retail m_Name coverage (0 unresolved files).
- Reported: the Graphic_* folder-scan behavior (task brief, full-textures.md section 3).
- Inferred: that directory case from Defs/source equals the case the shipped game requests; that the 8 override spellings are right.
- Not tested: on-device load (iOS case-sensitive FS), Unity re-import after rename, the real `probes/bootstrap` tree.
- Caveat: the earlier 2691-file fix is subsumed. Many files it left as `Name_off_east` become `Name_Off_east` because both
  Defs and m_Name say `_Off`; verify on device.
