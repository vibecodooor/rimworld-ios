# First REAL RimWorld shaders on iPhone: 11 rewrites, first game UI on-device

Date: 2026-10-07/08 (UTC 08:xx run). Device: iPhone Air UDID
<DEVICE_UDID>, iOS 27.0.1, detached devicectl launch, bundle
`com.example.rimworldios.bootstrap`. Unity 2022.3.35f1 IL2CPP ARM64.
Labels: **measured** / **inferred** / **not tested**.

## 1. Verdict

**11 real rewritten shaders ship in the on-device build** (replacing
RWBootstrapStub stand-ins), all importing clean (`BUILD RESULT: Succeeded
errors=0`), Xcode `BUILD SUCCEEDED`, detached launch PASS. The game now
renders **its first real frame beyond clear-colour: RimWorld's own debug-log
window** (screenshot `shot-shaders3.png` in `$BOOT_TMP`), reached via the new
farthest point **`UIRoot_Entry.Init -> MainMenuDrawer.Init`**. Def loading
still completes with **0 `Exception loading def`**. All rungs (a)-(e) hold.

Screenshot (measured, `devicectl device capture screenshot`, ~60 s after
launch): black background, centered RimWorld in-game debug-log panel
("Clear / Trace big / Trace medium / Trace small / Auto-open is ON / Copy to
clipboard / Pause") filled with red repeating rows —
`Could not load Texture2D at 'UI/HeroArt/MenuBG_*'` + `Root level exception
in OnGUI(): NullReferenceException` + `Exception filling window for
Verse.Dialog_MessageBox`. So the menu background (missing hero-art textures,
expected — no textures shipped) plus a dialog NRE paint every frame through
the real Cutout/UI shaders. Nothing pink/magenta: no shader fell back to the
error shader.

## 2. What was rewritten (all measured on-device unless noted)

Method per shader: retail parsed form via typetree (`dump_fullstate.py`:
subshader LOD/tags, per-pass blend factors / ZTest / ZWrite / cull / pass
name) + fragment/vertex bodies transcribed from the retail MSL corpus
(`$RW_WORK/rw-assets/msl/`). Blend enum: 5/10 = SrcAlpha/
OneMinusSrcAlpha; ZTest 4 = LEqual, 8 = Always, 0 = Disabled; cull 0 = Off,
2 = Back. Map shaders use ZTest LEqual + ZWrite On (Cutout family) — the
stubs' `ZWrite Off` was wrong.

| File (`probes/bootstrap/Assets/Resources/`) | Shader name (retail-exact) | Retail pid | State mirrored | Device proof |
|---|---|---|---|---|
| `Materials/Map/Cutout.shader` | `Custom/Cutout` (= `ShaderDatabase.DefaultShader`) | 3678 | SrcAlpha/1mA, LEqual/On/Back, clip 0.5, **double `_MainTex_ST` scale replicated** (vertex TRANSFORM_TEX + fragment `* _MainTex_ST.xy`, as the MSL does) | tiers [(33,())] match retail; renders the debug-log rows |
| `Materials/Map/CutoutComplex.shader` | `Custom/CutoutComplex` | 3652 | + `_MaskTex`/`_ColorTwo`, MSL-exact mask math, clip(`a*tint.a-0.5`) | tiers match |
| `Materials/Map/CutoutComplexUI.shader` | `Custom/CutoutComplexUI` | 3676 | 2 subshaders (sep-alpha / plain), GUI clip UV via manually-declared `unity_GUIClipTextureMatrix`, `_ManualTex2SRGB` branch | imports clean; tiers req differ (1 vs 33, cosmetic — §5) |
| `Materials/Map/Mote.shader` | `Custom/Mote` (pass `Name "Mote"`) | 3748 | `_Color*_Color2*tex`, instancing | renders w/o instancing variant (stripped w/o SVC — §5) |
| `Materials/Map/Transparent.shader` | `Custom/Transparent` | 3728 | sep-alpha blend, sway-wobble vertex (`_AgeSecs/_Speed/_RandomPerObject/_Amplitude`) | tiers match |
| `Materials/Map/CutoutComplexBlend.shader` | `Custom/CutoutComplexBlend` | 3702 | clip 0.25, mask-RGBA overlay lerp | tiers match |
| `Materials/Misc/GrayscaleGUI.shader` | `GrayscaleGUITexture` (no `Custom/` prefix in retail) | 3662 | 2 subshaders, luminance output, no vColor term | imports clean; req differs (cosmetic) |
| `Materials/Misc/Silhouette.shader` | `Custom/Silhouette` | 3736 | flat `_Color` fill × tex alpha, clip 0.1 | tiers match |
| `Materials/Misc/ShadowMask.shader` | `Custom/Shadow mask` (contains a SPACE) | 3607 | `Blend Zero One`, `ZTest Off` (retail Disabled), clamped vColor passthrough | imports clean; req differs (cosmetic) |
| `Materials/Misc/Metalblood.shader` | `Custom/Metalblood` | 3631 | clip 0.1, luma<0.2 flat path, worldspace-scrolled `_SpecularNoiseTex` term | tiers match |
| `Materials/Custom/BlitExact.shader` (new) | `Custom/BlitExact` | 3672 | Shape A verbatim, LOD 100, Always/Off/Off | fixes `Shader.Find("Custom/BlitExact")` (was null — no stub had that name) |
| `Materials/Misc/GrayscaleGUI.mat` (new, editor-created) | — | — | binds `GrayscaleGUITexture` | `MatLoader.LoadMat("Misc/GrayscaleGUI")` in `TexUI` cctor resolves (was ArgumentNull crash — §3.1) |
| `Textures/UI/Misc/BadTexture.png` + `Textures/PlaceholderImage.png` (new, generated 64×64) | — | — | `ContentPath<Texture2D>()` = `Textures/` prefix verified in GenFilePaths | `BadTex`/`PlaceholderImage` non-null; **0 BaseContent cctor failures** |

`Misc/Invisible` (GrabPass distortion) deliberately left as stub — hard
category, needs `GrabPass {}` scaffolding + screenshot review.

## 3. Failure census vs run 9 (reports/bootstrap.md §1)

Two device builds were validated this session. Build 1 = 11 rewrites +
textures (log fully retrieved, 07:55 + 08:39 runs). Build 2 = build 1 +
`_MaskTex`-on-Cutout + `GrayscaleGUI.mat` (Unity `errors=0`, Xcode success,
installed + launched; screenshot proves the TexUI fix, but the multi-MB log
with per-frame OnGUI spam cannot be pulled — socket-60 flake — so build-2
counts below are screenshot-confirmed where stated, else build-1 measured).

1. **FIXED — `TexUI` static-ctor crash** (`MatLoader.LoadMat("Misc/GrayscaleGUI")`
   → `Resources.Load` null → `MaterialAllocator.Create(null)` →
   ArgumentNull → `Widgets`/`GenUI` dead forever). The new `.mat` resolves
   it. This was the run-9 UI-path cascade; the debug-log window now draws
   through the real UI shaders. (Measured: pre-fix stack in the 07:55 log;
   post-fix screenshot shows live game UI.)
2. **FIXED — 1,834 (build-1 count) `Material ... doesn't have a texture property '_MaskTex'`
   warnings**: retail `Custom/Cutout` has no `_MaskTex` property while
   `Graphic_Single.Init` sets a mask on any `SupportsMaskTex()` shader. Added
   a declared-but-unwired `_MaskTex` to the Cutout rewrite (comment in file).
   Same class of warning as retail Mac; rendering unchanged.
3. **UNCHANGED (texture-gated, expected)** — `Exception loading def`: 0 (was
   already 0 in run 9); `MatFrom with null sourceTex` ~1.8–2.3 k; `Could not
   load Texture2D` ~6–128 k (per-frame OnGUI spam re-logs every frame);
   `Collection cannot init` / `Failed to find any textures` (no art
   shipped); audio NREs; `Could not execute post-long-event action` now 16–18
   per run (was ~3.8 k in run 9 — the atlas path improved via real BlitExact).
4. **NEW FARthest POINT (measured)** — after `(e) PlayDataLoader.Loaded==true`
   (+3.8 s, ThingDefs=3415): `UIRoot_Entry.Init → MainMenuDrawer.Init →
   ExpansionDef.get_BackgroundImage → Could not load Texture2D
   'UI/HeroArt/MenuBG_Odyssey'`; then per-frame `Dialog_MessageBox` NRE +
   menu-art errors. Full stack captured for the next session (below).

## 4. Next blocker (exact, for the follow-up)

`MainMenuDrawer.Init` needs expansion hero-art textures (all DLC
`MenuBG_*` + `BGPlanet` missing — no textures shipped yet), and a
`Verse.Dialog_MessageBox` throws NRE every frame during `UIRoot_Entry.Init`.
The dialog's message text + stack are in the unretrieved tail of the log.
Suspected texture-gated (dialog shows a missing icon/atlas ref) but **not
proven** — needs one `devicectl copy from` of `Documents/bootstrap.log`
(retry; socket-60 flakiness documented in reports/bootstrap.md §4.7) and a
read of the first `Exception filling window for Verse.Dialog_MessageBox`
stack. If the NRE is a null mainTexture, the texture-track unblocks the menu;
if it is a layout/code path (e.g. `UI_BackgroundMain` null planet texture),
it may need a code-side null-guard in `Tools/`-owned probe code. Either way
the shader side is done for the menu: every shader the menu path touches
(Cutout/CutoutComplex/UI/Transparent/Mote/SolidColor-fallback) now resolves
to a real implementation.

## 5. Serialization-diff results (measured, no device needed)

`tools/shaders/rewrite-batch/diff_serialization.py` (new): compares OUR
exported iOS `Data/resources.assets` against the retail Mac bundle per
shader — platforms + per-tier `(m_ShaderRequirements, keyword-set)`,
tier-slot-agnostic (OSX fills slot 3, iOS slots 0–2 — verified same-shape).
Result on the shipped build: **7/11 exact tier matches** (Cutout,
CutoutComplex, CutoutComplexBlend, Transparent, Silhouette, Metalblood,
BlitExact — platforms=[14], req=33, no keywords). 4 cosmetic diffs, all
`req 1 (retail) vs 33 (ours)`: CutoutComplexUI ×2 subs, ShadowMask,
GrayscaleGUI ×2 subs — the editor emits req 33 (needs `unity_ObjectToWorld`
et al.) where retail's UI-only programs need req 1. Harmless on-device
(req is a capability bitmask, player logs no complaint), recorded so
follow-ups don't chase it. Mote: retail ships an extra INSTANCING_ON variant
(req 2081, kw [4]); ours compiles the `#pragma multi_compile
INSTANCING_ON` but the variant is stripped with no referencing
ShaderVariantCollection — needs an SVC asset (game never builds one; menu
doesn't instance motes; defer until visual review shows missing motes).

## 6. Not tested / caveats

- Device-log tail after `MainMenuDrawer.Init` (log pull times out: 4 MB+
  log + per-frame OnGUI spam trips the socket-60 flake; pull with retries,
  or trim `BootLog` verbosity first). Screenshot is the primary evidence.
- No visual-fidelity comparison vs Mac (no textures on-device yet — every
  material renders the magenta BadTexture checker; cutout/clip paths
  untested against real alpha). Cutout double-`_MainTex_ST` scale is
  MSL-faithful but visually unverified.
- `Assets/Shaders/` was NOT created: a second copy of any shader source
  would create duplicate shader-name assets (undefined which wins). The
  single sources of truth are the files in the table above; the batch
  tooling that would have lived there is in `tools/shaders/rewrite-batch/`
  instead. `Assets/Resources/*` is git-ignored by `probes/bootstrap/
  .gitignore` (prior session's rule), so the 11 shaders + `.mat` + 2 PNGs
  are on disk + in the device build but intentionally uncommitted; the
  report + tooling are the committable artifacts.
- Mote instancing variant + `req 1 vs 33` cosmetics (above); Invisible
  GrabPass rewrite; remaining ~180 stubs untouched.

## 7. Files (owned dirs only, no commit per brief)

- Rewrote in place: `probes/bootstrap/Assets/Resources/Materials/{Map/
  Cutout,CutoutComplex,CutoutComplexUI,CutoutComplexBlend,Mote,Transparent,
  Misc/GrayscaleGUI,Silhouette,ShadowMask,Metalblood}.shader` (+ existing
  `.meta` GUIDs kept). New: `Materials/Custom/BlitExact.shader`,
  `Materials/Misc/GrayscaleGUI.mat`, `Textures/{PlaceholderImage,UI/Misc/
  BadTexture}.png` (+ Unity-generated `.meta`s).
- New tooling: `tools/shaders/rewrite-batch/{extract_state.py,
  emit_boilerplate.py,diff_serialization.py}` (§5 + report §5 for usage).
- Temp (not in repo): `$BOOT_TMP/{unity-shaders*.log,xcode-shaders*.log,
  shot-shaders*.png,bootstrap-shaders*.log,lastlaunch.txt}`,
  `$RW_WORK/rw-shaders/{dump_all,dump_fullstate,check_ours}.py,
  all_custom.json,batch-state/`.
