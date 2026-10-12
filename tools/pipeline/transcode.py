#!/usr/bin/env python3
"""RimWorld iOS pipeline step 2: PNG intermediates -> ASTC KTX containers.

Reads <work>/meta/textures.json (from extract.py), encodes each decoded PNG
with astc-encoder-py (native arm64/neon wheel, same library family as the
standalone astcenc CLI) at a per-class block size:

  tiny   (max dim <= 128): 4x4  — pixel-art sprites, hard alpha edges
  mid    (<= 512):          6x6  — Unity iOS default
  large  (> 512):           8x8  — terrain/menu BGs, halves memory vs 6x6

SRGB profile for color textures (colorspace==1/sRGB), LDR linear otherwise
(single-channel/linear masks). MEDIUM preset. RGB images are expanded to RGBA
(RimWorld sprites are alpha-tested/cutout; opaque RGB + A8 is rare).

Output: <out>/astc/<class>/<disk-stem>.ktx  (KTX1, ASTC2D container) plus
meta/transcode.json with per-asset sizes and PSNR spot-check data.

Why astc-encoder-py instead of the astcenc CLI: the CLI has no homebrew
formula and the GitHub release download is not reachable as a plain archive
from here; the PyPI wheel bundles the same ARM encoder (neon) and produced
byte-correct block output in testing. The future Unity import step re-encodes
from PNG anyway via the editor importer, so these KTX files serve as the
measured size/quality reference, not necessarily the final bundles.
"""
import argparse, io, json, math, os, struct, sys, time

import numpy as np
from PIL import Image

from astc_encoder.encoder import ASTCConfig, ASTCContext, ASTCImage, ASTCSwizzle
from astc_encoder import ASTCType, ASTCProfile, ASTCQualityPreset


def block_for(w, h):
    m = max(w, h)
    if m <= 128:
        return (4, 4, "tiny")
    if m <= 512:
        return (6, 6, "mid")
    return (8, 8, "large")


PROFILE = {  # Unity m_ColorSpace: 0 = linear/gamma?, 1 = sRGB-ish in practice
    "0": ASTCProfile.LDR, "1": ASTCProfile.LDR_SRGB, "None": ASTCProfile.LDR_SRGB,
}


def ktx1_astc(payload: bytes, w: int, h: int, bx: int, by: int, srgb: bool) -> bytes:
    # Minimal KTX1 (see KTX spec): identifier + 13x uint32 header + KV + image
    identifier = b"\xabKTX 11\xbb\r\n\x1a\n"
    gl_type = 0  # compressed
    gl_format = 0
    # COMPRESSED_RGBA_ASTC_6x6_KHR etc. per block size (sRGB variants 0x93D*)
    fmt_table = {
        (4, 4, False): 0x93B0, (5, 4, False): 0x93B1, (5, 5, False): 0x93B2,
        (6, 5, False): 0x93B3, (6, 6, False): 0x93B4, (8, 5, False): 0x93B5,
        (8, 6, False): 0x93B6, (8, 8, False): 0x93B7, (10, 5, False): 0x93B8,
        (10, 6, False): 0x93B9, (10, 8, False): 0x93BA, (10, 10, False): 0x93BB,
        (12, 10, False): 0x93BC, (12, 12, False): 0x93BD,
        (4, 4, True): 0x93D0, (5, 4, True): 0x93D1, (5, 5, True): 0x93D2,
        (6, 5, True): 0x93D3, (6, 6, True): 0x93D4, (8, 5, True): 0x93D5,
        (8, 6, True): 0x93D6, (8, 8, True): 0x93D7, (10, 5, True): 0x93D8,
        (10, 6, True): 0x93D9, (10, 8, True): 0x93DA, (10, 10, True): 0x93DB,
        (12, 10, True): 0x93DC, (12, 12, True): 0x93DD,
    }
    gl_internal = fmt_table[(bx, by, srgb)]
    header = struct.pack("<13I", 0x05040503, gl_type, 1, gl_format, gl_internal,
                         0x1401, w, h, 0, 0, 0, 1, 1)
    kv = struct.pack("<I", 0)  # no key-value data
    img = struct.pack("<I", len(payload)) + payload
    return identifier + header + kv + img


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2))
    if mse == 0:
        return float("inf")
    return 10 * math.log10(255 * 255 / mse)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True, help="extract.py --out dir")
    ap.add_argument("--out", required=True, help="dir for .ktx + transcode.json")
    ap.add_argument("--preset", default="MEDIUM",
                    choices=["FASTEST", "FAST", "MEDIUM", "THOROUGH"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--qa", type=int, default=10,
                    help="number of sprites for decode round-trip QA")
    args = ap.parse_args()

    recs = json.load(open(f"{args.work}/meta/textures.json"))
    preset = getattr(ASTCQualityPreset, args.preset)
    cfgs = {}
    for bx, by in ((4, 4), (6, 6), (8, 8)):
        for prof in (ASTCProfile.LDR_SRGB, ASTCProfile.LDR):
            cfgs[(bx, by, prof)] = ASTCContext(
                ASTCConfig(prof, bx, by, 1, preset), args.threads)
    swz = ASTCSwizzle()

    os.makedirs(args.out, exist_ok=True)
    t0 = time.time()
    out_recs, fails = [], []
    totals = {"tiny": [0, 0, 0], "mid": [0, 0, 0], "large": [0, 0, 0]}  # n, png, ktx
    px = 0
    qa_done = 0
    for i, r in enumerate(recs):
        if args.limit and i >= args.limit:
            break
        png = f"{args.work}/{r['source'] if r['source'] == 'core' else 'dlc/' + r['source']}/textures/{r['disk']}"
        if r.get("status") != "ok" or not os.path.exists(png):
            out_recs.append({**r, "astc": "skipped-no-png"})
            continue
        try:
            img = Image.open(png)
            w, h = img.size
            bx, by, cls = block_for(w, h)
            rgba = img.convert("RGBA")
            raw = np.asarray(rgba)
            prof = PROFILE.get(str(r.get("colorspace")), ASTCProfile.LDR_SRGB)
            ctx = cfgs[(bx, by, prof)]
            im = ASTCImage(ASTCType.U8, w, h, 1, raw.tobytes())
            enc = bytes(ctx.compress(im, swz))
            srgb = (prof == ASTCProfile.LDR_SRGB)
            ktx = ktx1_astc(enc, w, h, bx, by, srgb)
            rel = r["disk"][: -len(".png")] + ".ktx"
            dest = f"{args.out}/astc/{cls}/{rel}"
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "wb").write(ktx)
            px += w * h
            totals[cls][0] += 1
            totals[cls][1] += r.get("png_bytes", 0)
            totals[cls][2] += len(ktx)
            rec = {**r, "astc": "ok", "block": f"{bx}x{by}", "class": cls,
                   "ktx_bytes": len(ktx), "ktx_rel": f"astc/{cls}/{rel}"}
            # QA: decode round-trip PSNR on first N tiny sprites with alpha
            if qa_done < args.qa and cls == "tiny":
                try:
                    dim = ASTCImage(ASTCType.U8, w, h, 1)
                    ctx.decompress(enc, dim, swz)
                    back = np.frombuffer(bytes(dim.data), dtype=np.uint8).reshape(h, w, 4)
                    rec["qa_psnr_db"] = round(psnr(raw, back), 2)
                    if qa_done < 10:  # keep comparison PNGs (orig | decoded)
                        side = Image.new("RGBA", (w * 2, h), (0, 0, 0, 0))
                        side.paste(rgba, (0, 0))
                        side.paste(Image.fromarray(back, "RGBA"), (w, 0))
                        qd = f"{args.out}/qa/compare_{qa_done:02d}_{os.path.basename(rel)[:-4]}.png"
                        os.makedirs(os.path.dirname(qd), exist_ok=True)
                        side.convert("RGB").save(qd)
                        rec["qa_compare"] = os.path.basename(qd)
                    qa_done += 1
                except Exception as e:
                    rec["qa_error"] = repr(e)[:120]
            out_recs.append(rec)
        except Exception as e:
            fails.append({"disk": r.get("disk"), "error": repr(e)[:200]})
            out_recs.append({**r, "astc": f"FAIL {e!r}"[:160]})
        if (i + 1) % 1000 == 0:
            print(f"  {i + 1}/{len(recs)} ({round(time.time() - t0, 1)}s)", flush=True)

    summary = {
        "preset": args.preset, "n": len(out_recs), "failures": len(fails),
        "classes": {k: {"n": v[0], "png_bytes": v[1], "ktx_bytes": v[2]} for k, v in totals.items()},
        "total_ktx_bytes": sum(v[2] for v in totals.values()),
        "total_png_bytes": sum(v[1] for v in totals.values()),
        "megapixels": round(px / 1e6, 1),
        "secs": round(time.time() - t0, 1),
        "mpx_per_s": round(px / 1e6 / max(1e-3, time.time() - t0), 2),
    }
    json.dump({"summary": summary, "failures": fails[:50], "records": out_recs},
              open(f"{args.out}/transcode.json", "w"))
    print(json.dumps(summary, indent=1), flush=True)


if __name__ == "__main__":
    main()
