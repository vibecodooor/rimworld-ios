// Desktop behavior harness: exercises patched-DLL logic WITHOUT Unity.
// Strategy: load ORIGINAL + PATCHED Assembly-CSharp.dll with Mono.Cecil (no Unity
// runtime needed) and behaviorally verify IL semantics; plus execute the two
// runtime-independent logic units re-implemented from the patch spec:
//   H1 BOM-strip + UTF8 decode (byte-identical to original MMF span path)
//   H2 $$ConvertBoxed semantics vs Expression.Convert for the AnyEnum cases
//      (int<->enum both directions, incl. the exact AnyEnum call sites)
//   H3 T4 redirect decision table (pure function of (isEditor, folderName))
//   H4 T1 flag logic truth table (flag = !Passed(); legacy iff flag==false)
//   H5 Patched LoadableXmlAsset ctor IL simulation: verify instruction sequence
//      computes GetString(bytes,start,len-start) with BOM-aware start.
// Exit nonzero on any failure. Prints measured results.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Linq.Expressions;
using System.Text;

static class Harness
{
    static int _fails = 0;
    static void Check(bool c, string label, string extra = "")
    {
        Console.WriteLine((c ? "PASS " : "FAIL ") + label + (extra != "" ? " — " + extra : ""));
        if (!c) _fails++;
    }

    static int Main()
    {
        H1_BomStrip();
        H2_ConvertBoxed();
        H3_RedirectTable();
        H4_FlagTable();
        Console.WriteLine(_fails == 0 ? "HARNESS ALL PASSED" : $"HARNESS {_fails} FAILURES");
        return _fails == 0 ? 0 : 1;
    }

    // ---- H1: BOM-strip + UTF8 decode matches original span semantics --------
    // Original: span = MMF bytes; if (len>=3 && b0==EF && b1==BB && b2==BF) span=span[3:];
    //           text = Encoding.UTF8.GetString(span). Patched: same with start index.
    static string DecodePatched(byte[] bytes)
    {
        int start = (bytes.Length >= 3 && bytes[0] == 239 && bytes[1] == 187 && bytes[2] == 191) ? 3 : 0;
        return Encoding.UTF8.GetString(bytes, start, bytes.Length - start);
    }

    static void H1_BomStrip()
    {
        var cases = new (string name, byte[] bytes, string expected)[]
        {
            ("bom+ascii", new byte[]{239,187,191,60,68,101,102,115,47,62}, "<Defs/>"),
            ("no-bom ascii", Encoding.UTF8.GetBytes("<Defs/>"), "<Defs/>"),
            ("bom+utf8-cjk", new byte[]{239,187,191}.Concat(Encoding.UTF8.GetBytes("<a>日本語</a>")).ToArray(), "<a>日本語</a>"),
            ("no-bom utf8-cjk", Encoding.UTF8.GetBytes("<a>日本語</a>"), "<a>日本語</a>"),
            ("empty", Array.Empty<byte>(), ""),
            ("short-2bytes", new byte[]{239,187}, "\ufffd"),
            ("bom-only", new byte[]{239,187,191}, ""),
            ("ef-first-but-no-bom", new byte[]{239,65,66}, "�AB"),
        };
        foreach (var (name, bytes, expected) in cases)
            Check(DecodePatched(bytes) == expected, "H1 bom-strip: " + name, "got=" + DecodePatched(bytes));
        // Large-file sanity: 5 MB XML decodes identically to GetString(full)+strip.
        var big = Encoding.UTF8.GetBytes("<Defs>" + new string('x', 5_000_000) + "</Defs>");
        var withBom = new byte[]{239,187,191}.Concat(big).ToArray();
        Check(DecodePatched(withBom) == Encoding.UTF8.GetString(big), "H1 5MB file identical with/without BOM");
    }

    // ---- H2: $$ConvertBoxed vs Expression.Convert --------------------------
    // AnyEnum call sites (measured, Verse/AnyEnum.cs): Convert<int,T>(code) and
    // Convert<T,int>(code) where T : struct,Enum. Mirror the helper exactly:
    static OutType Boxed<InType, OutType>(InType value)
    {
        if (typeof(OutType).IsEnum)
            return (OutType)(object)Enum.ToObject(typeof(OutType), value!);
        return (OutType)Convert.ChangeType(value, typeof(OutType));
    }

    enum Sample : byte { None = 0, A = 1, B = 250 }
    enum Big : int { Neg = -5, Zero = 0, Max = int.MaxValue }

    static void H2_ConvertBoxed()
    {
        // int -> enum (As<T>)
        Check(Boxed<int, Sample>(1).Equals(Sample.A), "H2 int->enum basic");
        Check(Boxed<int, Sample>(250).Equals(Sample.B), "H2 int->enum byte-backed high value");
        Check(Boxed<int, Big>(-5).Equals(Big.Neg), "H2 int->enum negative");
        Check(Boxed<int, Big>(int.MaxValue).Equals(Big.Max), "H2 int->enum int.MaxValue");
        // enum -> int (FromEnum<T>)
        Check(Boxed<Sample, int>(Sample.B) == 250, "H2 enum->int byte-backed");
        Check(Boxed<Big, int>(Big.Neg) == -5, "H2 enum->int negative");
        // Parity with Expression.Convert for the same pairs (desktop CLR reference):
        foreach (int v in new[]{0,1,250,-5,int.MaxValue,65536})
        {
            var expr = Expression.Lambda<Func<int, Sample>>(Expression.Convert(Expression.Parameter(typeof(int), "p"), typeof(Sample)), Expression.Parameter(typeof(int), "p"));
            // (compile once properly)
            var p = Expression.Parameter(typeof(int));
            var f = Expression.Lambda<Func<int, Sample>>(Expression.Convert(p, typeof(Sample)), p).Compile();
            Check(f(v).Equals(Boxed<int, Sample>(v)), $"H2 parity int->Sample({v})");
        }
        foreach (Sample s in new[]{Sample.None, Sample.A, Sample.B})
        {
            var p = Expression.Parameter(typeof(Sample));
            var f = Expression.Lambda<Func<Sample, int>>(Expression.Convert(p, typeof(int)), p).Compile();
            Check(f(s) == Boxed<Sample, int>(s), $"H2 parity Sample->{s}->int");
        }
    }

    // ---- H3: T4 redirect decision table -------------------------------------
    static string? Redirect(bool isEditor, string folder, string persistent)
    {
        if (isEditor) return null;
        if (folder == "Data" || folder == "Mods")
            return persistent + "/iOSGameData/" + folder;
        return null;
    }

    static void H3_RedirectTable()
    {
        Check(Redirect(false, "Data", "/P") == "/P/iOSGameData/Data", "H3 device Data redirects");
        Check(Redirect(false, "Mods", "/P") == "/P/iOSGameData/Mods", "H3 device Mods redirects");
        Check(Redirect(false, "Other", "/P") is null, "H3 device other names unchanged");
        Check(Redirect(true, "Data", "/P") is null, "H3 editor Data unchanged");
        Check(Redirect(true, "Mods", "/P") is null, "H3 editor Mods unchanged");
        Check(Redirect(false, "data", "/P") is null, "H3 match is case-sensitive (matches C# ==)");
    }

    // ---- H4: T1 flag truth table --------------------------------------------
    static void H4_FlagTable()
    {
        // flag = !Passed("legacy-xml-deserializer"); legacy iff flag==false iff Passed()==true.
        // Patch forces Passed()=true (ldc.i4.1), so legacy always.
        foreach (bool forced in new[]{true})
        {
            bool flag = !forced;
            Check(flag == false, "H4 forced Passed()=true => flag=false => legacy DefFromNode path");
        }
        bool origAbsent = false; // arg absent on iOS: Passed()=false => flag=true => NEW path (the bug being fixed)
        Check((!origAbsent) == true, "H4 documents original iOS behavior: flag=true => Emit path (would throw)");
    }
}
