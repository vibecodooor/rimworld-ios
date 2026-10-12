using System;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.InteropServices;
using UnityEngine;

#if UNITY_EDITOR
namespace RWBootstrap
{
    public class TouchInput : MonoBehaviour { }
}
#else
namespace RWBootstrap
{
    // Map touch controls on top of Unity's touch->mouse simulation (tap = left click):
    //  - one-finger drag past a threshold pans (same path as middle-mouse drag: CameraDriver.desiredDollyRaw)
    //  - two fingers: pinch zooms (CameraDriver.desiredSize), midpoint drag pans
    //  - long press opens the colonist order menu (what right click does in Selector.HandleMapClicks)
    // While panning/pinching the selector's drag box is cancelled so mouse-up selects nothing.
    // Only real fingers (TouchType.Direct) gesture; trackpad/mouse/pencil stay plain clicks so
    // click-drag builds walls and box-selects. Trackpad two-finger scroll and pinch zoom via
    // Plugins/iOS/RWGestures.mm.
    [DefaultExecutionOrder(-100)] // before CameraDriver.Update consumes desiredDolly
    public class TouchInput : MonoBehaviour
    {
        const float PanStartPx = 24f;
        const float LongPressSec = 0.5f;

        static void Log(string s)
        {
            try { BootLog.Write("[TOUCH] " + s); } catch { }
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Spawn()
        {
            var go = new GameObject("TouchInput");
            DontDestroyOnLoad(go);
            go.AddComponent<TouchInput>();
        }

        static readonly FieldInfo DollyField = typeof(Verse.CameraDriver).GetField("desiredDollyRaw", BindingFlags.Instance | BindingFlags.NonPublic);
        static readonly FieldInfo SizeField = typeof(Verse.CameraDriver).GetField("desiredSize", BindingFlags.Instance | BindingFlags.NonPublic);

        [DllImport("__Internal")] static extern bool RWGestures_Install();
        [DllImport("__Internal")] static extern float RWGestures_TakeScrollY();
        [DllImport("__Internal")] static extern float RWGestures_TakePinch();
        [DllImport("__Internal")] static extern int RWKeys_CameraMask();
        static readonly FieldInfo KeyDollyField = typeof(Verse.CameraDriver).GetField("desiredDolly", BindingFlags.Instance | BindingFlags.NonPublic);
        static readonly FieldInfo VelocityField = typeof(Verse.CameraDriver).GetField("velocity", BindingFlags.Instance | BindingFlags.NonPublic);
        bool loggedKeyLag;
        int lastKeyMask;
        bool gesturesInstalled;

        // Real fingers only, in order.
        readonly List<Touch> fingers = new List<Touch>();

        Vector2 startPos;
        float startTime;
        bool panning, gestured, longPressDone, pendingOrderMenu;
        float lastPinchDist;
        Vector2 lastMid;

        void Awake() { Log("TouchInput.Awake dolly=" + (DollyField != null) + " size=" + (SizeField != null)); }

        static bool MapActive()
        {
            return Verse.Current.ProgramState == Verse.ProgramState.Playing && Verse.Find.CurrentMap != null
                && !RimWorld.Planet.WorldRendererUtility.WorldSelected && Verse.Find.CameraDriver != null;
        }

        static bool OverWindow(Vector2 screenPos)
        {
            // Touch y is bottom-up; UI y is top-down and scaled.
            var ui = new Vector2(screenPos.x, Screen.height - screenPos.y) / Verse.Prefs.UIScale;
            return Verse.Find.WindowStack.GetWindowAt(ui) != null;
        }

        static void CancelDragBox()
        {
            try { Verse.Find.Selector.dragBox.active = false; } catch { }
        }

        void Update()
        {
            try { Tick(); } catch (Exception e) { Log("EXC " + e.GetType().Name + " " + e.Message); }
        }

        void Tick()
        {
            if (!gesturesInstalled)
            {
                try { gesturesInstalled = RWGestures_Install(); if (gesturesInstalled) Log("native trackpad gestures installed"); }
                catch (Exception e) { gesturesInstalled = true; Log("native gestures EXC " + e.Message); }
            }
            TrackpadZoom();
            KeyboardDolly();
            fingers.Clear();
            for (int i = 0; i < Input.touchCount; i++)
            {
                var ft = Input.GetTouch(i);
                if (ft.type == TouchType.Direct) fingers.Add(ft);
            }
            int n = fingers.Count;
            if (n == 0) { panning = false; gestured = false; longPressDone = false; return; }
            if (!MapActive()) return;
            var cam = Verse.Find.CameraDriver;

            if (n == 1)
            {
                var t = fingers[0];
                if (t.phase == TouchPhase.Began)
                {
                    startPos = t.position; startTime = Time.unscaledTime;
                    panning = false; longPressDone = false;
                    gestured = OverWindow(t.position); // gestures never start on UI windows
                    return;
                }
                if (gestured && !panning) return;
                if (!panning && (t.position - startPos).magnitude > PanStartPx) { panning = true; gestured = true; }
                if (panning)
                {
                    CancelDragBox();
                    Pan(cam, t.deltaPosition);
                    return;
                }
                if (!longPressDone && Time.unscaledTime - startTime > LongPressSec)
                {
                    longPressDone = true; gestured = true;
                    CancelDragBox();
                    pendingOrderMenu = true; // runs in OnGUI where Event.current exists
                }
                return;
            }

            // Two or more fingers: pinch zoom + midpoint pan.
            var a = fingers[0]; var b = fingers[1];
            CancelDragBox();
            float dist = (a.position - b.position).magnitude;
            Vector2 mid = (a.position + b.position) * 0.5f;
            if (!gestured || !panning || a.phase == TouchPhase.Began || b.phase == TouchPhase.Began)
            {
                gestured = true; panning = true; lastPinchDist = dist; lastMid = mid;
                return;
            }
            if (lastPinchDist > 1f && dist > 1f && SizeField != null)
            {
                float size = (float)SizeField.GetValue(cam) * (lastPinchDist / dist);
                size = Mathf.Clamp(size, cam.config.sizeRange.min, cam.config.sizeRange.max);
                SizeField.SetValue(cam, size);
            }
            Pan(cam, mid - lastMid);
            lastPinchDist = dist; lastMid = mid;
        }

        // Hardware keyboard: held WASD/arrows straight from GCKeyboard (no iOS key-repeat delay).
        // CameraDriverOnGUI rebuilds desiredDolly from Unity's laggy key state each frame; this
        // runs first in the next Update, before CameraDriver.Update reads it.
        void KeyboardDolly()
        {
            int m;
            try { m = RWKeys_CameraMask(); } catch { return; }
            // With a keyboard connected, its real state always wins, including "nothing held":
            // Unity's key-up arrives late on iOS, which made the camera glide on after release.
            if (m < 0 || !MapActive() || KeyDollyField == null) return;
            if (GUIUtility.keyboardControl != 0) return; // typing in a text field
            var cam = Verse.Find.CameraDriver;
            float r = cam.config.dollyRateKeys;
            Vector2 d = Vector2.zero;
            if ((m & (2 | 32)) != 0) d.x = -r;
            if ((m & (8 | 128)) != 0) d.x = r;
            if ((m & (1 | 16)) != 0) d.y = r;
            if ((m & (4 | 64)) != 0) d.y = -r;
            KeyDollyField.SetValue(cam, d);
            // Stop dead when the last camera key is released (no coasting).
            if (m == 0 && lastKeyMask != 0 && VelocityField != null) VelocityField.SetValue(cam, Vector3.zero);
            lastKeyMask = m;
            if (!loggedKeyLag && m == 0 && Input.GetKey(KeyCode.W)) { loggedKeyLag = true; Log("W released per GCKeyboard but Unity Input.GetKey(W)=true (iOS key-up lag confirmed)"); }
        }

        // Trackpad: pinch scales the view; two-finger scroll up zooms in, down zooms out.
        void TrackpadZoom()
        {
            float scroll = 0f, pinch = 1f;
            try { scroll = RWGestures_TakeScrollY(); pinch = RWGestures_TakePinch(); } catch { return; }
            if ((scroll == 0f && pinch == 1f) || !MapActive() || SizeField == null) return;
            var cam = Verse.Find.CameraDriver;
            float size = (float)SizeField.GetValue(cam);
            size *= Mathf.Exp(scroll * 0.004f);
            if (pinch > 0.01f) size /= pinch;
            SizeField.SetValue(cam, Mathf.Clamp(size, cam.config.sizeRange.min, cam.config.sizeRange.max));
        }

        static void Pan(Verse.CameraDriver cam, Vector2 deltaPx)
        {
            if (DollyField == null || deltaPx == Vector2.zero) return;
            // Same scaling as CameraDriver's middle-drag; touch y is up, so both axes invert.
            Vector2 d = -deltaPx / Verse.Prefs.UIScale / Verse.UI.CurUICellSize() * Verse.Prefs.MapDragSensitivity;
            DollyField.SetValue(cam, (Vector2)DollyField.GetValue(cam) + d);
        }

        void OnGUI()
        {
            if (!pendingOrderMenu) return;
            pendingOrderMenu = false;
            try { OpenOrderMenu(); } catch (Exception e) { Log("order menu EXC " + e.GetType().Name + " " + e.Message + "\n" + e.StackTrace); }
        }

        // Mirrors Selector.HandleMapClicks right-click branch.
        static void OpenOrderMenu()
        {
            var sel = Verse.Find.Selector;
            var pawns = sel.SelectedPawns;
            if (pawns == null || pawns.Count == 0) { Log("long press: no pawn selected"); return; }
            Vector3 at = Verse.UI.MouseMapPosition();
            RimWorld.FloatMenuContext ctx;
            List<Verse.FloatMenuOption> list = RimWorld.FloatMenuMakerMap.GetOptions(pawns, at, out ctx);
            Log("long press at " + at + " options=" + (list == null ? 0 : list.Count));
            if (list == null || list.Count == 0) return;
            var auto = RimWorld.FloatMenuMakerMap.GetAutoTakeOption(list);
            if (auto != null) { auto.Chosen(true, null); return; }
            string title = ctx != null && !ctx.IsMultiselect ? ctx.FirstSelectedPawn.LabelCap.ToString() : null;
            var menu = new Verse.FloatMenuMap(list, title, at);
            menu.givesColonistOrders = true;
            Verse.Find.WindowStack.Add(menu);
        }
    }
}
#endif
