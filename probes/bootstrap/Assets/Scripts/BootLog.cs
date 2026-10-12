using System;
using System.IO;
using System.Text;
using UnityEngine;

namespace RWBootstrap
{
    public static class BootLog
    {
        static readonly object gate = new object();
        static string path;
        static bool hooked;
        static int writes;

        public static string Path
        {
            get
            {
                if (path == null) path = System.IO.Path.Combine(Application.persistentDataPath, "bootstrap.log");
                return path;
            }
        }

        public static void Write(string line) { Write(line, true); }

        static void Write(string line, bool echo)
        {
            // Unity already prints its own log to stdout; echo ours for devicectl --console.
            if (echo) try { Console.WriteLine(line); } catch { }
            string stamp = DateTime.UtcNow.ToString("HH:mm:ss.fff") + " t" + System.Threading.Thread.CurrentThread.ManagedThreadId + " ";
            lock (gate)
            {
                try
                {
                    // Keep pulls small: devicectl copy flakes on big files.
                    if (++writes % 200 == 0 && new FileInfo(Path).Length > 8 * 1024 * 1024)
                    {
                        string prev = Path.Replace("bootstrap.log", "bootstrap.prev.log");
                        if (File.Exists(prev)) File.Delete(prev);
                        File.Move(Path, prev);
                    }
                    File.AppendAllText(Path, stamp + line + "\n", Encoding.UTF8);
                }
                catch { }
            }
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Init()
        {
            if (hooked) return;
            hooked = true;
            try { File.AppendAllText(Path, "\n===== NEW RUN " + DateTime.UtcNow.ToString("o") + " =====\n"); } catch { }
            Write("[BOOT] BootLog.Init (SubsystemRegistration) dataPath=" + Application.dataPath + " persistent=" + Application.persistentDataPath);
            Application.logMessageReceivedThreaded += OnLog;
            AppDomain.CurrentDomain.UnhandledException += (s, e) =>
                Write("[UNHANDLED] terminating=" + e.IsTerminating + " " + e.ExceptionObject);
        }

        static void OnLog(string condition, string stack, LogType type)
        {
            Write("[" + type + "] " + condition + (string.IsNullOrEmpty(stack) ? "" : "\n    " + stack.Replace("\n", "\n    ")), false);
        }
    }
}
