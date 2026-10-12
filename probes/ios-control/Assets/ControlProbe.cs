using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using System.Xml.Serialization;
using UnityEngine;

// Minimal control probe: tile grid + text + tap + persistence.
// Authored from scratch for Track B M1 gate. No game files.
public class ControlProbe : MonoBehaviour
{
    const int GridW = 12, GridH = 8;
    const string StateFile = "control_state.txt";
    const string ProbeLogFile = "managed_probe.log";

    int[,] tiles = new int[GridW, GridH];
    int tapCount = 0;
    string statusLine = "boot";
    string probeSummary = "probes: pending";
    GUIStyle labelStyle;
    StringBuilder logBuf = new StringBuilder();
    static ControlProbe instance;
    static readonly Queue<Action> mainQueue = new Queue<Action>();

    [Serializable]
    public class RoundTrip
    {
        public int tapCount;
        public string device;
        public List<int> samples = new List<int>();
    }

    void Log(string s)
    {
        string line = "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + s;
        Debug.Log("[ControlProbe] " + s);
        lock (logBuf) { logBuf.AppendLine(line); }
    }

    void FlushLog()
    {
        try
        {
            string p = Path.Combine(Application.persistentDataPath, ProbeLogFile);
            lock (logBuf) { File.AppendAllText(p, logBuf.ToString()); logBuf.Length = 0; }
        }
        catch (Exception e) { Debug.LogError("FlushLog failed: " + e); }
    }

    void Awake()
    {
        instance = this;
        // checkerboard init
        for (int x = 0; x < GridW; x++)
            for (int y = 0; y < GridH; y++)
                tiles[x, y] = (x + y) % 2;
        LoadState();
        Application.lowMemory += () => { Log("lowMemory callback received"); };
    }

    void Start()
    {
        Log("Start: persistentDataPath=" + Application.persistentDataPath);
        Log("Start: platform=" + Application.platform + " version=" + Application.version);
        RunManagedProbes();
        StartCoroutine(Heartbeat());
        statusLine = "taps=" + tapCount + " restored";
    }

    IEnumerator Heartbeat()
    {
        while (true)
        {
            yield return new WaitForSeconds(5f);
            FlushLog();
        }
    }

    void Update()
    {
        // worker-thread -> main-thread marshal drain
        lock (mainQueue)
        {
            while (mainQueue.Count > 0) mainQueue.Dequeue()();
        }
        // touch
        if (Input.touchCount > 0)
        {
            foreach (var t in Input.touches)
                if (t.phase == TouchPhase.Began) OnTap(t.position);
        }
        // mouse (editor / fallback)
        if (Input.GetMouseButtonDown(0)) OnTap(Input.mousePosition);
    }

    void OnTap(Vector2 pos)
    {
        tapCount++;
        // map screen tap to grid cell (bottom area is grid in OnGUI coords; use normalized)
        int cx = (int)(pos.x / Screen.width * GridW);
        int cy = (int)(pos.y / Screen.height * GridH);
        if (cx >= 0 && cx < GridW && cy >= 0 && cy < GridH)
            tiles[cx, cy] = 1 - tiles[cx, cy];
        statusLine = "tap #" + tapCount + " at " + pos;
        Log("Tap " + tapCount + " at " + pos);
        SaveState();
        FlushLog();
    }

    void SaveState()
    {
        try
        {
            var sb = new StringBuilder();
            sb.AppendLine("tapCount=" + tapCount);
            for (int y = 0; y < GridH; y++)
            {
                var row = new char[GridW];
                for (int x = 0; x < GridW; x++) row[x] = tiles[x, y] == 0 ? '.' : '#';
                sb.AppendLine(new string(row));
            }
            File.WriteAllText(Path.Combine(Application.persistentDataPath, StateFile), sb.ToString());
        }
        catch (Exception e) { Log("SaveState FAILED: " + e.GetType().Name + ": " + e.Message); }
    }

    void LoadState()
    {
        try
        {
            string p = Path.Combine(Application.persistentDataPath, StateFile);
            if (!File.Exists(p)) { Log("LoadState: no prior state (fresh install)"); return; }
            string[] lines = File.ReadAllLines(p);
            if (lines.Length > 0 && lines[0].StartsWith("tapCount="))
                int.TryParse(lines[0].Substring(9), out tapCount);
            for (int y = 0; y < GridH && y + 1 < lines.Length; y++)
                for (int x = 0; x < GridW && x < lines[y + 1].Length; x++)
                    tiles[x, y] = lines[y + 1][x] == '#' ? 1 : 0;
            Log("LoadState: restored tapCount=" + tapCount);
        }
        catch (Exception e) { Log("LoadState FAILED: " + e.GetType().Name + ": " + e.Message); }
    }

    void OnApplicationPause(bool paused)
    {
        Log("OnApplicationPause(" + paused + ")");
        if (paused) { SaveState(); FlushLog(); }
    }

    void OnApplicationFocus(bool focus)
    {
        Log("OnApplicationFocus(" + focus + ")");
        if (!focus) { SaveState(); FlushLog(); }
    }

    void OnApplicationQuit()
    {
        Log("OnApplicationQuit");
        SaveState(); FlushLog();
    }

    // ---------- M2 managed probes ----------
    int passCount = 0, failCount = 0;
    void Check(string name, bool ok, string detail = "")
    {
        if (ok) passCount++; else failCount++;
        Log("PROBE " + (ok ? "PASS" : "FAIL") + " " + name + (detail != "" ? " :: " + detail : ""));
    }

    // native-to-managed callback target
    static int nativeCallbackValue = -1;
    delegate int IntFunc(int v);
    [AOT.MonoPInvokeCallback(typeof(IntFunc))]
    static int NativeCallback(int v) { nativeCallbackValue = v * 2; return nativeCallbackValue; }

    void RunManagedProbes()
    {
        try
        {
            // 1. generics over value types
            var dict = new Dictionary<int, long>();
            var list = new List<Vector3>(1024);
            for (int i = 0; i < 1000; i++) { dict[i] = (long)i * i; list.Add(new Vector3(i, i + 1, i + 2)); }
            long sum = 0; foreach (var kv in dict) sum += kv.Value;
            Check("generics-valuetypes", sum == 332833500L && list[999].z == 1001f, "sum=" + sum);

            // 2. reflection type lookup + Activator
            Type t = Type.GetType("System.Text.StringBuilder");
            object sb = t != null ? Activator.CreateInstance(t) : null;
            Check("reflection-activator", sb is StringBuilder, "type=" + (t != null ? t.FullName : "null"));

            // 3. delegates (multicast, closure, generic Func)
            int acc = 0;
            Action a = () => acc += 1;
            a += () => acc += 10;
            a();
            Func<int, int, int> add = (x, y) => x + y;
            Check("delegates", acc == 11 && add(3, 4) == 7, "acc=" + acc);

            // 4. exceptions (throw/catch/finally, nested)
            string exPath = "";
            try
            {
                try { throw new InvalidOperationException("inner-test"); }
                catch (InvalidOperationException e) { exPath += "caught-inner;"; throw new ArgumentException("outer", e); }
            }
            catch (ArgumentException e) { exPath += "caught-outer:" + (e.InnerException != null ? e.InnerException.Message : "?"); }
            finally { exPath += ";finally"; }
            Check("exceptions", exPath == "caught-inner;caught-outer:inner-test;finally", exPath);

            // 5. XML round-trip
            var rt = new RoundTrip { tapCount = 42, device = SystemInfo.deviceModel, samples = new List<int> { 1, 2, 3 } };
            string xml;
            var ser = new XmlSerializer(typeof(RoundTrip));
            using (var sw = new StringWriter()) { ser.Serialize(sw, rt); xml = sw.ToString(); }
            RoundTrip back;
            using (var sr = new StringReader(xml)) { back = (RoundTrip)ser.Deserialize(sr); }
            Check("xml-roundtrip", back.tapCount == 42 && back.samples.Count == 3, "len=" + xml.Length);

            // 6. native-to-managed callback (reverse P/Invoke; simulate via delegate marshal)
            // NOTE: must use a concrete (non-generic) delegate type: IL2CPP
            // cannot build a function pointer for an open generic Func<,>.
            IntFunc cb = NativeCallback;
            IntPtr fp = System.Runtime.InteropServices.Marshal.GetFunctionPointerForDelegate(cb);
            var back2 = (IntFunc)System.Runtime.InteropServices.Marshal.GetDelegateForFunctionPointer(fp, typeof(IntFunc));
            int r = back2(21);
            GC.KeepAlive(cb);
            Check("native-callback", r == 42 && nativeCallbackValue == 42, "r=" + r);

            // 7. worker thread + main-thread marshal
            // NOTE: must NOT block on a WaitHandle here: the completion runs
            // on the main thread, so pump mainQueue while waiting.
            int workerResult = 0;
            bool workerDone = false;
            ThreadPool.QueueUserWorkItem(_ =>
            {
                int s = 0; for (int i = 0; i < 100; i++) s += i;
                int captured = s;
                lock (mainQueue) mainQueue.Enqueue(() => { workerResult = captured; workerDone = true; });
            });
            var sw7 = System.Diagnostics.Stopwatch.StartNew();
            while (!workerDone && sw7.ElapsedMilliseconds < 10000)
            {
                lock (mainQueue) { while (mainQueue.Count > 0) mainQueue.Dequeue()(); }
                Thread.Sleep(50);
            }
            Check("thread-marshal", workerDone && workerResult == 4950, "workerResult=" + workerResult);

            // 8. GC pressure (allocate + collect, ensure no crash)
            try
            {
                var tmp = new List<byte[]>();
                for (int i = 0; i < 40; i++) tmp.Add(new byte[256 * 1024]);
                tmp.Clear(); tmp = null;
                GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect();
                Check("gc-pressure", true, "heap=" + GC.GetTotalMemory(false));
            }
            catch (Exception e) { Check("gc-pressure", false, e.GetType().Name); }

            // 9. file IO round-trip in persistentDataPath
            try
            {
                string p = Path.Combine(Application.persistentDataPath, "io_probe.txt");
                File.WriteAllText(p, "hello-ios");
                Check("file-io", File.ReadAllText(p) == "hello-ios", p);
            }
            catch (Exception e) { Check("file-io", false, e.GetType().Name + ": " + e.Message); }

            // 10. DateTime / culture-invariant formatting
            Check("datetime", DateTime.UtcNow.Year >= 2026, DateTime.UtcNow.ToString("o"));

            // 11. synthetic tap self-test (fresh install only): exercises the
            // tap -> tile flip -> SaveState -> LoadState pipeline without a finger.
            if (tapCount == 0 && !File.Exists(Path.Combine(Application.persistentDataPath, "selftest_done.txt")))
            {
                try
                {
                    int before = tiles[3, 4];
                    int tapsBefore = tapCount;
                    OnTap(new Vector2(Screen.width * 0.30f, Screen.height * 0.55f));
                    // OnTap already saved; reload into a scratch check.
                    // NOTE: OnTap maps (0.30W, 0.55H) -> cell (3,4).
                    int afterTap = tapCount;
                    LoadState();
                    File.WriteAllText(Path.Combine(Application.persistentDataPath, "selftest_done.txt"), "ok");
                    Check("tap-persist-selftest",
                        afterTap == tapsBefore + 1 && tapCount == afterTap && tiles[3, 4] != before,
                        "taps " + tapsBefore + "->" + afterTap + " tile(3,4) " + before + "->" + tiles[3, 4]);
                }
                catch (Exception e) { Check("tap-persist-selftest", false, e.GetType().Name + ": " + e.Message); }
            }

            probeSummary = "probes: " + passCount + " pass / " + failCount + " fail";
            Log(probeSummary);
        }
        catch (Exception e)
        {
            Check("probe-harness", false, "harness threw: " + e);
        }
        FlushLog();
    }

    void OnGUI()
    {
        if (labelStyle == null)
        {
            labelStyle = new GUIStyle(GUI.skin.label);
            labelStyle.fontSize = 28;
        }
        float W = Screen.width, H = Screen.height;
        float topH = 220f;
        // header text
        GUI.Label(new Rect(20, 10, W - 40, 60), "TRACK B CONTROL PROBE", labelStyle);
        var small = new GUIStyle(GUI.skin.label); small.fontSize = 20;
        GUI.Label(new Rect(20, 70, W - 40, 40), statusLine, small);
        GUI.Label(new Rect(20, 110, W - 40, 40), probeSummary, small);
        GUI.Label(new Rect(20, 150, W - 40, 40), "tap anywhere to flip a tile + persist", small);
        // grid
        float gy = topH;
        float cw = (W - 40) / GridW;
        float ch = (H - gy - 20) / GridH;
        for (int x = 0; x < GridW; x++)
            for (int y = 0; y < GridH; y++)
            {
                Rect r = new Rect(20 + x * cw, gy + y * ch, cw - 2, ch - 2);
                Color c = tiles[x, y] == 0 ? new Color(0.2f, 0.3f, 0.8f) : new Color(0.9f, 0.6f, 0.1f);
                Color old = GUI.color;
                GUI.color = c;
                GUI.Box(r, "");
                GUI.color = old;
            }
    }
}
