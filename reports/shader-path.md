# Shader path: transplant vs rewrite (RimWorld 1.6.4871, Unity 2022.3.35f1)

Date: 2026-10-07. Scope: ONLY `tools/shaders/*` (new) + this report. Game
bundle read-only; all work in `$RW_WORK/rw-shaders/` (prior agent's dir,
salvaged) and the rw-assets MSL corpus. Editor: 2022.3.35f1 + iOS module.
Labels: **[measured]** = ran it; **[inferred]** = reasoned; **[not tested]**.

## 1. What the previous agent left (salvage report)

- `dump_parsed.py / dump_pass.py / dump_pass2.py` — ran, produced
  `parsed3.json` (BlitExact/Cutout/CutoutComplex properties, tags, blob
  headers). **Salvageable but lossy:** pass render state (blend/cull/ztest)
  read via the wrong accessor so all came out null; names/props/blob headers
  are fine. Superseded by `dump_state2.py` (this session, typetree-based).
- `probe/` Unity project — created and importable (2022.3.35f1), but
  `Assets/Shaders|Editor|Materials` were **empty**: no shaders written, no
  builds run, no Mac-vs-iOS comparison done. Reused as the PATH 1 vehicle.
- No rewrite attempts, no Mac-vs-iOS deltas, no transplant attempt existed.
- `tools/shaders/` did not exist. Created this session: `rewrite-template.shader`,
  `transplant_probe.py`.

## 2. PATH 1 TRANSPLANT — measured result: kills the naive form, refined form open

Experiment [measured, logs `probe-build*.log`, bundles in
`probe/Bundles/{osx,ios}/`]: wrote 2 trivial ShaderLab shaders mirroring
retail shapes (`RWProbe/BlitExact` = opaque `_MainTex` blit;
`RWProbe/Mote` = transparent `_Color*_Color2*tex`, pass Name "Mote"), built
one AssetBundle per shader for **StandaloneOSX** and **iOS**, compared the
serialized Shader objects with UnityPy.

- `platforms=[14]` (Metal) on **both** targets; `m_ShaderRequirements`,
  keyword tables, `m_ProgramMask`, `m_HasInstancingVariant` identical
  OSX-vs-iOS. Retail Mac shaders match this shape exactly (223/223 type-0
  passes `platforms=[14]`; req values seen retail: 1/33/227/2049/2275/2081).
- **The ONLY serialization delta is the tier slot**: OSX fills only
  `m_PlayerSubPrograms[3]`; iOS fills slots 0,1,2 with the same blob
  (blob headers byte-identical: `0x34 0x34 0 0x68 ...`). [measured]
- **But the blob bytes are NOT interchangeable** [measured]: MSL *text* in
  the vertex programs is identical, but fragment programs differ —
  OSX emits `float`/`texture2d<float>` precision, iOS emits
  `half`/`texture2d<half>` (`half4 u_xlat16_*`). So the iOS player expects
  half-precision FS code (at least for these shapes); copying the retail
  OSX blob into tier slots 0–2 would hand the iOS renderer full-float MSL.
  Whether the iOS player accepts that without recompile artifacts is
  **[not tested]** — no device run, no player-log check.
- Keyword-index subtlety [measured]: `#pragma multi_compile_instancing`
  does NOT emit an INSTANCING_ON variant into the bundle; explicit
  `#pragma multi_compile INSTANCING_ON` + a ShaderVariantCollection holding
  the `""` and `INSTANCING_ON` variants reproduces the retail shape exactly
  (probe: `kwIdx=[4] req=2081` both targets, matching retail
  `Custom/Mote`). Retail has 15 INSTANCING_ON + 24 FOG_* keyworded shaders
  out of 191.
- Edge cases found while auditing [measured]: 23 passes (19 shaders) have
  `platforms=[] type=1/2 mask=0` (GrabPass / procedural stubs, e.g.
  `Custom/Invisible` sub 0 pass 0 is a type-2 grab pass; the real program is
  pass 1). Transplant must skip/recreate these, not copy them. ~30 passes
  reference `_GrabTexture` (screen-space distortion: Darkness, heat
  distortion, Invisible) — needs a `GrabPass {}` in any rewrite and correct
  tier handling in any transplant.
- Verdict on PATH 1: **naive blob copy is NOT recommended** (precision
  mismatch + tier-slot rewrite + 23 empty passes to special-case, all without
  device validation). A refined transplant (patch tier slots 0–2 with the OSX
  blob, keep/extend validation on-device with player logs) remains possible
  and is scripted reproducibly via `tools/shaders/transplant_probe.py`
  (`--build/--compare/--msl-diff`), but its success criterion can only be met
  on a physical device, which is outside this session's scope.

## 3. PATH 2 REWRITE — measured: works for the simple shapes

- `tools/shaders/rewrite-template.shader` Shape A is the exact, minimal
  equivalent of `Custom/BlitExact`, and it **imports clean in 2022.3.35f1
  batchmode with no shader errors** [measured, `probe-import-check.log`].
  Shapes B (Cutout) and C (Mote) are MSL-derived drafts in the same file's
  comment block (split one per .shader to use); Shape C's instancing
  requirement above is baked into the draft.
- MSL complexity census for costing [measured]: median program ~1.7 KB;
  fragment bodies for Cutout/CutoutComplex(+Blend)/Mote are 15–40 lines of
  straight-line arithmetic once Unity boilerplate (ObjectToClip, _MainTex_ST,
  instancing prologues) is factored out. State (blend/tags/queue/LOD/props)
  is fully recoverable from the parsed form via `dump_state2.py`.
- **Recommend PATH 2 (rewrite).** Evidence: (a) probe proves the editor
  accepts minimal ShaderLab and emits the exact retail serialization shape
  for these programs; (b) no precision/tier risk — the editor generates
  correct iOS halves itself; (c) MSL sources are small and readable.

## 4. Cost estimate for all 191 Custom shaders

[measured inputs: 191 objects; subshader counts 189×1 + 2×2; blend histogram
129 SrcAlpha/OneMinusSrcAlpha + 39 premultiplied + 31 opaque + 8 exotic;
keyworded 15 INSTANCING_ON + 24 FOG_*; ~30 GrabTexture passes; 23 empty
type-1/2 passes to skip.]

- ~130 simple blit/tint/cutout/mote shapes (Shape A/B/C family): scripted
  state extraction + per-shader 10–20-line HLSL. Mostly mechanical.
- ~35 medium (mask blend, scroll/UV anim, vertex wobble, fog keywords):
  each needs its MSL read line-by-line.
- ~25 hard (GrabTexture distortion, multi-pass stencil/silhouette, terrain/
  water, World shaders): need GrabPass scaffolding + screenshot review.
- Estimate [inferred]: 2–4 days for the mechanical 130 (incl. a batch
  build + serialization-diff harness like `transplant_probe.py --compare`
  asserting platforms/req/keywords per shader), 1–2 weeks for the
  remaining ~60 incl. visual review against the Mac build. On-device
  validation (screenshot diff per shader family) is **[not tested]** and
  gates any "done" claim.

## 5. Files

- `tools/shaders/rewrite-template.shader` (Shape A live + validated; B/C as
  commented drafts), `tools/shaders/transplant_probe.py` (PATH 1
  reproduce: `--build/--compare/--msl-diff`).
- Temp dir only (not committed): probe project + bundles + logs,
  `dump_state2.py`, `compare_bundles.py`, `dump_blob.py`, `parsed3.json`.

## 6. Not tested

~~Device load of either path;~~ refined-transplant acceptance of float MSL on
iOS (PATH 1 refined form still open — no device run attempted); fog/instancing
variant coverage beyond the Mote probe.

## 7. Addendum (8 Oct 2026): PATH 2 validated on-device

Follow-up work built on this report's rewrite templates
(`reports/shaders-real.md`, `reports/shader-muse-wave.md` — read those for
details, not repeated here): 11+ real rewrites (Cutout/CutoutComplex/Mote/
Transparent/BlitExact/…) shipped in the on-device build
(`com.example.rimworldios.bootstrap`, iPhone/iOS 27.0.1), Xcode
`BUILD SUCCEEDED`, game's debug-log window rendering through the real
rewritten shaders with no error-shader fallback. The Shape B double
`_MainTex_ST` scale flagged as an open question in §3/templates above was
resolved: replicate it (vertex TRANSFORM_TEX + fragment `* _MainTex_ST.xy`);
the template in `tools/shaders/rewrite-template.shader` now reflects this.
This closes the "no device claims" caveat on the PATH 2 recommendation while
PATH 1 (even refined) still has no device evidence.
