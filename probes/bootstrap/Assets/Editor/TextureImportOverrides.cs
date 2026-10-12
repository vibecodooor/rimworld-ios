using UnityEditor;
using UnityEngine;

// Per-folder iPhone TextureImporter overrides for the bootstrap probe's
// Assets/Resources/Textures/ tree (ContentFinder paths, case preserved).
// Policy (from reports/reimport-pipeline.md class split + menu-unblock §6):
//   - UI/HeroArt (4K MenuBG_*/BGPlanet): ASTC 8x8, cap 2048 (jetsam guard;
//     five 4K RGBA textures ~130MB VRAM uncompressed).
//   - mid textures (Things/Terrain/World, default): ASTC 6x6.
//   - small UI sprites (<=128px, UI/Widgets, UI/Buttons, UI/Icons,
//     UI/Cursors, UI/Commands, UI/Abilities, UI/CodexEntries,
//     UI/Overlays, UI/Misc, UI/Developer, Designations, Damage,
//     Other, Things/Mote speech symbols): RGBA32 on iPhone too
//     (pixel-art crispness; ~6650 tiny textures are mostly small).
// Preserved from import_manifest.json per texture (manifest is the source
// of truth; this file only sets platform format + size cap):
//   - isReadable for the 7 readable_true entries (2 Placeholder*, CursorCustom,
//     3 Anomaly command/overlay/weapon, LiberationSans fallback).
//   - filterMode / wrapU/V / aniso / mipmaps / sRGB stay as Unity imported
//     them (extracted from source headers at transcode time); this
//     postprocessor does NOT touch them, only iPhone format + max size.
// Runs on every reimport; idempotent (sets the same values each time).

public class TextureImportOverrides : AssetPostprocessor
{
    static readonly string[] ReadableHints =
    {
        "PlaceholderImage_Gear", "PlaceholderImage",
        "UI/Cursors/CursorCustom",
        "DestroyUnnaturalCorpse", "ShamblerScarOverlay", "NerveSpiker",
        "LiberationSans SDF - Fallback",
    };

    void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith("Assets/Resources/Textures/"))
            return;
        var importer = (TextureImporter)assetImporter;

        string rel = assetPath.Substring("Assets/Resources/Textures/".Length);
        bool isHeroArt = rel.StartsWith("UI/HeroArt/");
        bool isTinyUI = IsTinyUIPath(rel);

        var settings = new TextureImporterPlatformSettings
        {
            name = "iPhone",
            overridden = true,
            resizeAlgorithm = TextureResizeAlgorithm.Mitchell,
        };
        if (isHeroArt)
        {
            settings.maxTextureSize = 2048;
            settings.format = TextureImporterFormat.ASTC_8x8;
        }
        else if (isTinyUI)
        {
            settings.maxTextureSize = 128;
            settings.format = TextureImporterFormat.RGBA32;
        }
        else
        {
            settings.maxTextureSize = 1024;
            settings.format = TextureImporterFormat.ASTC_6x6;
        }
        settings.textureCompression = TextureImporterCompression.Compressed;
        settings.compressionQuality = 50;
        importer.SetPlatformTextureSettings(settings);

        foreach (string hint in ReadableHints)
        {
            if (rel.Contains(hint))
            {
                importer.isReadable = true;
                break;
            }
        }
    }

    static bool IsTinyUIPath(string rel)
    {
        string[] tinyRoots =
        {
            "UI/Widgets/", "UI/Buttons/", "UI/Icons/", "UI/Cursors/",
            "UI/Commands/", "UI/Abilities/", "UI/CodexEntries/",
            "UI/Overlays/", "UI/Misc/", "UI/Developer/",
            "UI/Paths/", "UI/Designators/",
            "Designations/", "Damage/", "Other/",
            "Things/Mote/SpeechSymbols/", "Things/Mote/",
        };
        foreach (string root in tinyRoots)
        {
            if (rel.StartsWith(root))
                return true;
        }
        return false;
    }
}
