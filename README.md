# RimWorld on iPad / iPhone

A fan project that runs RimWorld 1.6 natively on iPad and iPhone: an iOS Unity 2022.3.35f1 IL2CPP player built around the game's own (patched) `Assembly-CSharp.dll`, re-imported textures and audio, and rewritten shaders. On an iPad Pro M5 it holds 120 fps with 100 colonists at 3x speed.

**This repository contains no game files, no game code and no shaders.** You need your own copy of RimWorld. Everything is built on your own Mac from your own install.

> Not affiliated with or endorsed by Ludeon Studios. Rights holders: open an issue or contact the repo owner and it will be taken down promptly.

## Get the game

Buy the **DRM-free** copy at **[rimworldgame.com](https://rimworldgame.com)**. This project needs it, not the Steam build. Please support the developers.

You also need the DLCs you want to play (Royalty, Ideology, Biotech, Anomaly, Odyssey). Tested on **1.6.4871 rev595**.

## What you need

- An Apple silicon Mac with Xcode and Unity **2022.3.35f1** (iOS module)
- An iPad or iPhone with Developer Mode on
- A free or paid Apple ID for signing
- About 60 GB free disk

## How to build it

Follow [REPLICATE.md](REPLICATE.md) step by step. Scripts contain placeholders you fill in with your own values: `<repo>`, `<TEAM_ID>`, `<DEVICE_UDID>`, `$RW_WORK`. Find them all with:

```sh
grep -rnE '<repo>|<TEAM_ID>|<DEVICE_UDID>|\$RW_WORK|com\.example\.' .
```

## Status

- Current state and recipes: [HANDOFF.md](HANDOFF.md)
- Research notes: [reports/](reports/)
- Shaders: not included. The analysis and rewrite tooling is in `tools/shaders/`, but the shaders themselves are derived from the game's and are not shared, so the build will not render correctly until they are rebuilt. This is the main open gap.
- Running unmodified Mac games on iOS lives in a separate project: [macos-on-ios](https://github.com/zorrobyte/macos-on-ios)

Never commit or share game content, built apps or IPAs.

The audio import lists (`Assets/Editor/Audio*.tsv`) are generated from your own install by `tools/pipeline/apply_audio.py`.
