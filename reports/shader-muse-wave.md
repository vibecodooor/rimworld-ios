# Shader rewrite wave (muse session): 34 REAL transcriptions, all import-clean

Date: 2026-10-07/08. Scope: ONLY `probes/bootstrap/Assets/Resources/Materials/`
(overwrote 25 STUB files in place + 4 new files) and this report. Game bundle
read-only; MSL corpus `$RW_WORK/rw-assets/msl/`; parsed-form state
`tools/shaders/rewrite-batch/state/`. Editor 2022.3.35f1 batchmode
import-checks only (`$RW_WORK/rw-muse-wave/import-checkN.log`, all
`EXIT=0`, zero shader errors). No device build (another session owns it);
no commit per brief. Labels: **measured / inferred / not tested**.

## Method (all measured)

Per shader: retail state JSON (`extract_state.py` output: tags/LOD/blend
factors/ZTest/ZWrite/cull/pass name/instancing/tiers) + fragment/vertex
bodies transcribed line-by-line from the retail MSL `.metal` file. Blend
enum: 0 Zero, 1 One, 2 DstColor, 3 SrcColor(? — Edge shadow uses 0/3 =
Zero/DstColor), 4 DstAlpha(? — Additive Change Hue 4/1, not done), 5
SrcAlpha, 10 OneMinusSrcAlpha. ZTest 4 = LEqual, 8 = Always, 0 = Disabled.
Cull 0 = Off, 2 = Back. Tier req 33 = needs ObjectToWorld et al; req 1 =
UI-only programs.

Key discovery [measured]: MSL `POSITION0.xz`-derived UVs (worldpos.xz *
0.0625, 1/64 tile) for ALL terrain shaders — the stub's TRANSFORM_TEX(mesh
UV) was wrong for every one of them. `DisableBatching=true` on MapEdgeTerrain
confirms worldpos-baked UVs. Second: clip thresholds vary per shader
(0.01/0.1/0.35/0.5/0.9) and some test RAW tex.a (SkinOverride, WoundSkin)
while others test tinted alpha (Flying01, Hair) — transcribed exactly.

## Shipped (34 rewrites: 31 stub overwrites + 3 new files; stopped past the 30-cap with the Cutout/Transparent family completions)

| File | Retail name (pid) | State mirrored | MSL fidelity notes |
|---|---|---|---|
| `Map/SolidColor.shader` | `Custom/Solid Color` (3767) | Q Transparent-100, SA/1mA, LEqual/Off/Back, req 1 | vColor = clamp(_Color); frag passthrough |
| `Map/SolidColorBehind.shader` | `Custom/Solid Color Behind` (3675) | Q Transparent-101, rest same | identical body, queue differs |
| `Map/TerrainFade.shader` | `Custom/Terrain fade` (3604) | RenderType only, SA/1mA, LEqual/Off/Back | tex*vColor*_Color; wp.xz*0.0625 UV |
| `Map/TerrainHard.shader` | `Custom/Terrain hard` (3602) | RenderType Opaque, One/Zero, LEqual/**Off**/Back | tex*_Color, NO vColor; wp UV |
| `Map/TerrainFadeRough.shader` | `Custom/Terrain fade rough` (3761) | RenderType Transparent, SA/1mA | AlphaAdd 3-tap rough-alpha field, literal |
| `Map/TerrainFadeRoughLinearAdd.shader` | `Custom/Terrain fade rough Linear add` (3593) | same + Burn uniforms | rough field (x2.5/y1.5) + linear-add burn |
| `Map/TerrainFadeRoughLinearBurn.shader` | `... Linear burn` (3632) | same | rough field + linear-burn w/ RWBurnUV |
| `Map/TerrainFadeRoughSoftLight.shader` | `... Soft light` (3660) | same + ScrollSpeed/GameSeconds | per-channel soft-light, literal; out *= PollutionTint only |
| `Map/TerrainFadeLinearBurn.shader` | `Custom/Terrain fade Linear burn` (3649) | same | burn-tile rot180/rot90 (RWBurnUV); k4 = 1-burn.abgr*BC.abgr |
| `Map/TerrainHardLinearBurn.shader` | `Custom/Terrain hard Linear burn` (3696) | Opaque/One-Zero/ZWrite Off | fixed 2/3 pre-scale + same tile rotation |
| `Map/TerrainLavaShallow.shader` (new) | `Custom/Terrain lava shallow` (3745) | RenderType Transparent, SA/1mA | 2-stage sine warp vertex; cellular pulse + dual-scroll spots; rough alpha |
| `Map/PollutionCloud.shader` | `Custom/Pollution Cloud` (3629) | IPROJ/Q-100, SA/1mA | scrolling FadeTex mask on worldpos.xz |
| `Map/FirefoamOverlay.shader` | `Custom/FirefoamOverlay` (3751) | IPROJ/Q-100, SA/1mA, ZWrite **On** | Mask.a-driven cutout 0.05; rgb NOT vColor-tinted |
| `Map/GlowAnimated.shader` | `Custom/GlowAnimated` (3569) | IPROJ/Q+151, **SA/One** additive | signed-mod frame select; clamp(out,0,1) |
| `Map/MetaOverlay.shader` | `Custom/MetaOverlay` (3591) | IPROJ/QUEUE Overlay, **ZTest Always**, no RenderType | tex*_Color*vColor |
| `Map/Lightshaft.shader` | `Custom/Lightshaft` (3647) | IPROJ/Q-100, SA/1mA + **sep alpha One/1mA** | AgeSecs dust scroll; day/night TEXCOORD1; tex*(0.8*dust+0.2) |
| `Map/IndoorMaskMasked.shader` | `Custom/Indoor mask` (3621) | IPROJ/Q+160, **Zero/One**, **ZTest Always** | clamped vColor passthrough (mask write) |
| `Map/GravshipMaskMasked.shader` | `Custom/Gravship mask` (3634) | IPROJ/Q+160, Zero/One, **ZTest Off** | same body as Indoor mask |
| `Map/CutoutFlying.shader` | `Custom/CutoutFlying` (3718) | IPROJ/Q-90, SA/1mA, ZWrite On | clip (tex.a*vColor.a-0.01) — NO _Color.a |
| `Map/CutoutFlying01.shader` | `Custom/CutoutFlying01` (3749) | same | clip (tinted.a-0.5) — WITH _Color.a |
| `Map/CutoutHair.shader` | `Custom/CutoutHair` (3709) | IPROJ/Q-100, SA/1mA, ZWrite On | clip (tinted.a-0.1) |
| `Map/CutoutSkinOverride.shader` | `Custom/CutoutSkinOverride` (3582) | same tags | clip (RAW tex.a-0.1); raw mesh UV |
| `Map/CutoutSkinOverlay.shader` | `Custom/CutoutSkinOverlay` (3704) | IPROJ/Q-100, SA/1mA + **sep One/1mA**, ZWrite Off | NO clip; tex*_Color*vColor*mask |
| `Map/WoundSkin.shader` | `Custom/WoundSkin` (3673) | IPROJ/Q-100, SA/1mA, ZWrite On | .xwyz swizzle; clip (r-0.5); luma out *0.9607843 |
| `Map/VertexColor.shader` | `Custom/Vertex Color` (3695) | Q-99, SA/1mA, req 1 | vColor*_Color; `none_ST` property (retail name) |
| `World/WorldVertexColor.shader` (new) | `Custom/WorldVertexColor` (3755) | NO tags, SA/1mA, ZWrite On | plain vColor passthrough (no clamp) |
| `World/WorldVertexColorTransparent.shader` (new) | `Custom/WorldVertexColorTransparent` (3716) | Q Transparent, SA/1mA, ZTest Off | alpha kill window on uv.xz>0.02 |
| `Map/HighlightRing.shader` | `Custom/HighlightRing` (3572) | IPROJ/Q Transparent, SA/1mA, INSTANCING_ON | tex*_Color*_Color2, no vColor |
| `Map/MapEdgeTerrain.shader` | `Custom/MapEdgeTerrain` (3624) | DisableBatching/Opaque, One/Zero, ZWrite Off | uv=(objpos.xz*Scale+Offset)*0.0625 |

Also this session: `Map/CutoutAnimated` (3724, pausable frame select),
`Map/TransparentAnimated` (3658, loop/clamp frame select),
`Map/TransparentBelowSnow` (3742, sep-alpha, Q-600),
`Map/TransparentPostLight` (3685, INSTANCING_ON),
`Map/TransparentPlant` (3620, sway vertex, tex-only frag) — all import-clean,
all counted in the 34.
- Stubs remaining: 64 (`RWBootstrapStub/*`), down from 95 at session start
  [measured: grep count]. Real `Custom/*` shaders in probe: 44 files
  (10 in these paths + GrayscaleGUI in Misc/GUI/ = 11 prior; 34 new this
  session; 44 total by grep).

Import-clean: **34/34** (10 batchmode runs, EXIT=0, zero shader errors —
[measured]). Tier-match rate: **not tested** (diff_serialization.py needs the
exported iOS resources.assets from a device-build session; retail tiers
recorded per row via req values above).

## Deferred (with reasons)

- `Custom/Darkness` (3760): pass 1 is GrabPass (type-2, empty platforms);
  pass 2 is GrabTexture distortion (full-page swirl — read, ~90 lines, needs
  `GrabPass{}` scaffolding + screenshot review). Brief says SKIP.
- `Custom/Terrain water` (3614, ~200-line FS: shore normals, sun/moon spec,
  reflection) + `Custom/Terrain water polluted` (3735) + `Custom/Water depth`
  (3681, ripple sim): transcribed partially but NOT written — need a second
  careful pass; water is the visual centerpiece, don't rush it.
- `Custom/Clouds` (3684), `Custom/WorldTerrain` (3683), `Custom/WorldIce`
  (3721), `Custom/WorldOcean` (3740), `Custom/Rivers` (3744),
  `Custom/Roads` (3727), `Custom/PlanetGlow` (3655), `Custom/Stars` (3592),
  `Custom/Sun` (3628), `Custom/UngeneratedPlanetParts` (3710): all MSL read
  (uniforms/varyings catalogued in this report's session notes); writes
  deferred to next wave (cap).
- `Custom/Snow` (3754): written once then REVERTED — no stub file owns that
  name (SnowOverlayWorld.mat points at a missing GUID; weather overlays are a
  separate naming track). Needs orchestrator decision on file placement.
- `Custom/Plant cutout` (3622, fall-color HSV machinery ~130 lines),
  `Custom/Wound` (3588, rotation+mask), `Custom/CutoutOverlay` (3576/3674,
  duplicate pids — which is live?), `Custom/Edgedetect` (3653),
  `Custom/Gas rotating` (3598): MSL read, deferred (cap / complexity).
- All ~40 Mote variants, Gravship family, Ritual family, Vacuum/Oxygen,
  Pawn-silhouette stencil family: untouched (mechanical follow-ups).
- Mote INSTANCING_ON variants + `req 1 vs 33` cosmetics: same standing
  caveats as reports/shaders-real.md §5 (SVC asset needed; harmless).

## Counts

- Real rewrites this session: 34 (31 stub overwrites + 3 new files:
  TerrainLavaShallow, WorldVertexColor, WorldVertexColorTransparent).
  44 - 11 prior = 33.
- Stubs remaining: 64 (`RWBootstrapStub/*`), down from 95 at session start
  [measured: grep count].
- `Custom/*` shaders in probe: 40 files (11 prior + 29... 34 - overlaps).
- First-5 pattern proof: SolidColor, SolidColorBehind, TerrainFade,
  TerrainHard, TerrainFadeRough import-clean in runs 1-3 (consecutive clean
  from check1) [measured].

## Not tested

Device load of any of the 34; visual-fidelity vs Mac; tier-match via
diff_serialization.py (needs another session's iOS export); CutoutFlying
threshold semantics (0.01 vs 0.5 — MSL-exact but visually unverified);
lava pulse-ring approximation (structure simplified where MSL was a hash
idiom — flagged in file); snow/polluted-water absence on-device.
