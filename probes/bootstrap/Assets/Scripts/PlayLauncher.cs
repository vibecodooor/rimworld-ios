using System;
using UnityEngine;

namespace RWBootstrap
{
    // Lives on the Play scene's GameRoot. Attaches the game's components the way retail
    // level1 has them (measured with UnityPy): GameRoot {LatestVersionGetter, Root_Play},
    // Camera {BlackScreenFixer, ColorCorrectionCurves, CameraDriver}, Subcameras {SubcameraDriver},
    // ScreenFixerDummy {BlackScreenFixer}. Types are resolved by name: the game assemblies are
    // iOS-only plugins and BlackScreenFixer is internal.
    public class PlayLauncher : MonoBehaviour
    {
        static Type Game(string fullName)
        {
            foreach (var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t = a.GetType(fullName);
                if (t != null) return t;
            }
            return null;
        }

        static void Attach(string goName, string typeName)
        {
            try
            {
                var go = GameObject.Find(goName);
                var t = Game(typeName);
                if (go == null || t == null) { BootLog.Write("[PLAY][EXC] missing " + goName + "/" + typeName); return; }
                go.AddComponent(t);
                BootLog.Write("[PLAY] " + goName + " += " + typeName);
            }
            catch (Exception e) { BootLog.Write("[PLAY][EXC] " + goName + " += " + typeName + ": " + e); }
        }

        void Awake()
        {
            BootLog.Write("[PLAY] PlayLauncher.Awake scene=" + gameObject.scene.name);
            // Camera first: CameraDriver.Awake looks up ReverbZoneDummy; Root_Play.Start
            // (next frame) reads CameraDriver/ColorCorrectionCurves/SubcameraDriver.
            Attach("Camera", "Verse.BlackScreenFixer");
            Attach("Camera", "UnityStandardAssets.ImageEffects.ColorCorrectionCurves");
            Attach("Camera", "Verse.CameraDriver");
            Attach("Subcameras", "Verse.SubcameraDriver");
            Attach("ScreenFixerDummy", "Verse.BlackScreenFixer");
            Attach("GameRoot", "RimWorld.LatestVersionGetter");
            Attach("GameRoot", "Verse.Root_Play");
        }
    }
}
