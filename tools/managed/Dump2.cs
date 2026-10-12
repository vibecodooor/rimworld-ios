using Mono.Cecil;
using Mono.Cecil.Cil;
static class D2 {
  public static void Dump2(TypeDefinition t) {
    if (t.Name == "GraphicDatabase" || t.Name == "ShaderDatabase" || t.Name == "MaterialPool" || t.Name == "WorldComponent_GravshipController" || t.Name == "MatBases" || t.Name == "GenDraw" || t.Name == "ContentFinder") {
      System.Console.WriteLine("===== " + t.FullName);
      foreach (var m in t.Methods) {
        if (!m.HasBody) continue;
        var strs = new System.Collections.Generic.List<string>();
        foreach (var ins in m.Body.Instructions)
          if (ins.OpCode == OpCodes.Ldstr) strs.Add((string)ins.Operand);
        if (strs.Count > 0) {
          System.Console.WriteLine("  --- " + m.Name + "/" + m.Parameters.Count);
          foreach (var s in strs) System.Console.WriteLine("      ldstr \"" + s + "\"");
        }
      }
    }
    foreach (var n in t.NestedTypes) Dump2(n);
  }
}
