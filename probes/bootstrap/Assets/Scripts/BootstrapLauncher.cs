using System;
using System.Reflection;
using UnityEngine;

namespace RWBootstrap
{
    // Lives on the Entry scene's GameRoot. Attaches the game's own Root_Entry /
    // LatestVersionGetter (precompiled, iOS-only plugins) at Awake and reports
    // game-init progress by polling statics (log markers for the bootstrap ladder).
    public class BootstrapLauncher : MonoBehaviour
    {
        float nextPoll;
        string lastState = "";
        bool rootStartSeen, globalInitSeen, loadStartSeen, loadDoneSeen;
        float t0;

        void Awake()
        {
            t0 = Time.realtimeSinceStartup;
            BootLog.Write("[BOOT] (a0) Launcher.Awake scene=" + gameObject.scene.name + " unity=" + Application.unityVersion + " platform=" + Application.platform + " memMB=" + (GC.GetTotalMemory(false) >> 20));
#if UNITY_IOS && !UNITY_EDITOR
#if !RW_NO_SEEDS
            try
            {
                AotSeeds.Touch();
                BootLog.Write("[BOOT] AotSeeds.Touch() ok");
            }
            catch (Exception e) { BootLog.Write("[BOOT][EXC] AotSeeds.Touch: " + e); }
#else
            BootLog.Write("[BOOT] AotSeeds DISABLED (RW_NO_SEEDS A/B build)");
#endif
            try
            {
                var asm = typeof(Verse.Root_Entry).Assembly;
                BootLog.Write("[BOOT] (a) Assembly-CSharp loaded: " + asm.FullName + " types=" + asm.GetTypes().Length);
            }
            catch (ReflectionTypeLoadException rtle)
            {
                BootLog.Write("[BOOT][EXC] (a) GetTypes ReflectionTypeLoadException; loaderExceptions=" + rtle.LoaderExceptions.Length);
                for (int i = 0; i < Math.Min(rtle.LoaderExceptions.Length, 40); i++) BootLog.Write("   LE: " + rtle.LoaderExceptions[i]);
            }
            catch (Exception e) { BootLog.Write("[BOOT][EXC] (a) assembly probe: " + e); }
            try
            {
                gameObject.AddComponent<RimWorld.LatestVersionGetter>();
                gameObject.AddComponent<Verse.Root_Entry>();
                BootLog.Write("[BOOT] Root_Entry + LatestVersionGetter attached (Start runs next frame)");
            }
            catch (Exception e) { BootLog.Write("[BOOT][EXC] AddComponent Root_Entry: " + e); }
            try
            {
                gameObject.AddComponent<DiagMenu>();
                BootLog.Write("[BOOT] DiagMenu attached");
            }
            catch (Exception e) { BootLog.Write("[BOOT][EXC] AddComponent DiagMenu: " + e); }
            try
            {
                gameObject.AddComponent<TapDriver>();
                BootLog.Write("[BOOT] TapDriver attached");
            }
            catch (Exception e) { BootLog.Write("[BOOT][EXC] AddComponent TapDriver: " + e); }
            BootLog.Write("[BOOT] launcher Awake done");
#else
            gameObject.AddComponent<DiagMenu>();
            BootLog.Write("[BOOT] non-iOS player: game assembly not attached");
#endif
        }

#if UNITY_IOS && !UNITY_EDITOR
        static object GetStatic(Type t, string field)
        {
            var f = t.GetField(field, BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
            return f == null ? "<nofield " + field + ">" : f.GetValue(null);
        }

        void Update()
        {
            if (Time.realtimeSinceStartup < nextPoll) return;
            nextPoll = Time.realtimeSinceStartup + 1f;
            try
            {
                var root = typeof(Verse.Root);
                bool gi = (bool)GetStatic(root, "globalInitDone");
                if (!rootStartSeen)
                {
                    var re = GetComponent<Verse.Root_Entry>();
                    if (re != null && re.musicManagerEntry != null)
                    {
                        rootStartSeen = true;
                        BootLog.Write("[BOOT] (b) Root_Entry.Start completed (musicManagerEntry set) at +" + (Time.realtimeSinceStartup - t0).ToString("F1") + "s");
                    }
                }
                if (gi && !globalInitSeen)
                {
                    globalInitSeen = true;
                    BootLog.Write("[BOOT] (c) CheckGlobalInit completed (globalInitDone=true) at +" + (Time.realtimeSinceStartup - t0).ToString("F1") + "s");
                }
                bool loaded = Verse.PlayDataLoader.Loaded;
                object ev = null;
                var cur = GetStatic(typeof(Verse.LongEventHandler), "currentEvent");
                if (cur != null && !(cur is string))
                {
                    var ef = cur.GetType().GetField("eventText", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                    var ek = cur.GetType().GetField("eventTextKey", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                    var aa = cur.GetType().GetField("doAsynchronously", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                    ev = "text='" + ef?.GetValue(cur) + "' key='" + ek?.GetValue(cur) + "' async=" + aa?.GetValue(cur);
                }
                if (ev != null && ev.ToString().Contains("async=True") && !loadStartSeen)
                {
                    loadStartSeen = true;
                    BootLog.Write("[BOOT] (d) async long event running (PlayDataLoader.LoadAllPlayData expected; legacy deserializer forced by T1) at +" + (Time.realtimeSinceStartup - t0).ToString("F1") + "s");
                }
                if (loaded && !loadDoneSeen)
                {
                    loadDoneSeen = true;
                    BootLog.Write("[BOOT] (e) PlayDataLoader.Loaded==true at +" + (Time.realtimeSinceStartup - t0).ToString("F1") + "s");
                }
                string state = "gi=" + gi + " loaded=" + loaded + " ev=" + (ev ?? "none")
                    + " ThingDefs=" + Verse.DefDatabase<Verse.ThingDef>.DefCount
                    + " allDefsHint=" + SafeCount()
                    + " memMB=" + (GC.GetTotalMemory(false) >> 20);
                if (state != lastState) { lastState = state; BootLog.Write("[POLL] " + state); }
            }
            catch (Exception e) { BootLog.Write("[POLL][EXC] " + e); }
        }

        static string SafeCount()
        {
            try { return Verse.DefDatabase<RimWorld.StatDef>.DefCount + "/" + Verse.DefDatabase<Verse.TerrainDef>.DefCount; }
            catch (Exception e) { return "err:" + e.GetType().Name; }
        }
#endif
    }
}
