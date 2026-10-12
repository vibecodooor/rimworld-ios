#!/usr/bin/env python3
"""Copy extracted texture PNGs into the Unity project (pipeline step 5, see REPLICATE.md).

usage: copy_textures.py <full_dir> <project_dir> [--apply] [--verify]
  full_dir     extract output (has import_manifest.json, core/, dlc/...)
  project_dir  probes/bootstrap
  --apply      copy (default: dry run, prints counts)
  --verify     compare the plan with the existing Assets/Resources/Textures tree
               (case-insensitive paths + md5), no writes

Rules (reports/full-textures.md section 4):
- every manifest row of kind "texture": intermediate -> Resources/textures/<path> (from
  target_project_path, which is Assets/Resources/... for core and Assets/data/<pack>/... for DLCs);
- same target from several packs: later pack wins (Core<Royalty<Ideology<Biotech<Anomaly<Odyssey);
- extra placements from texture_extras.tsv (stem fallbacks the game resolves and Texture2D assets
  stored under sounds/ containers), placed at the path the game requests;
- generated_textures/: our own PlaceholderImage/BadTexture (not game art) placed last.
Writes lowercase paths; run casefix_full.py --apply afterwards for the true case (step 6).
"""
import argparse, csv, hashlib, json, os, re, shutil, sys

ORDER = ["core", "Royalty", "Ideology", "Biotech", "Anomaly", "Odyssey"]
HERE = os.path.dirname(os.path.abspath(__file__))


def plan(full):
    m = json.load(open(os.path.join(full, "import_manifest.json")))
    rows = [a for a in m["assets"] if a["kind"] == "texture" and a.get("target_project_path")]
    rows.sort(key=lambda a: ORDER.index(a["source"]) if a["source"] in ORDER else len(ORDER))
    out = {}
    for a in rows:  # later pack overwrites
        # core rows target Assets/Resources/textures/..., DLC rows Assets/data/<pack>/textures/...;
        # both are looked up by the game as Resources textures/<path>
        rel = re.sub(r"^Assets/(Resources|data/[^/]+)/", "", a["target_project_path"])
        if not rel.lower().startswith("textures/") or rel.lower().startswith("textures/unmapped/"):
            continue  # fonts/SDF atlases, sounds/ containers, unmapped: not ContentFinder lookups
        out[rel.lower()] = os.path.join(full, a["intermediate"])
    with open(os.path.join(HERE, "texture_extras.tsv")) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            out[r["target"].lower()] = os.path.join(full, r["intermediate"])
    # our own 64x64 placeholders (reports/shaders-real.md), replace the retail ones
    gen = os.path.join(HERE, "generated_textures")
    for d, _, fs in os.walk(gen):
        for f in fs:
            if f.endswith(".png"):
                out[("textures/" + os.path.relpath(os.path.join(d, f), gen)).lower()] = os.path.join(d, f)
    return out


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("full"); ap.add_argument("project")
    ap.add_argument("--apply", action="store_true"); ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    p = plan(a.full)
    missing = [s for s in p.values() if not os.path.exists(s)]
    print(f"{len(p)} textures planned, {len(missing)} intermediates missing")
    res = os.path.join(a.project, "Assets", "Resources")
    if a.verify:
        have = {}
        for d, _, fs in os.walk(os.path.join(res, "Textures")):
            for f in fs:
                if f.endswith(".png"):
                    full = os.path.join(d, f)
                    have[os.path.relpath(full, res).lower()] = full
        only_plan = sorted(set(p) - set(have)); only_tree = sorted(set(have) - set(p))
        diff = [k for k in set(p) & set(have) if os.path.exists(p[k]) and md5(p[k]) != md5(have[k])]
        print(f"tree {len(have)}; only in plan {len(only_plan)}; only in tree {len(only_tree)}; content differs {len(diff)}")
        for k in (only_plan + only_tree + diff)[:20]:
            print("  ", k)
        sys.exit(0 if not (only_plan or only_tree or diff) else 1)
    if a.apply:
        for rel, src in p.items():
            dst = os.path.join(res, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        print(f"copied {len(p)} files into {res}")


if __name__ == "__main__":
    main()
