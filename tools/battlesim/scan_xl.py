#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_xl.py — batch-run aisim over XL maps and emit a verdict TSV.

Pipeline per map:
  <map.h3m> --h3mtxt--> <tmp.json> --aisim.simulate_map--> row

The h3mtxt binary path comes from --h3mtxt or $H3MTXT (default: the
build-native binary in this repo's sibling checkout if present).

Usage:
  python3 scan_xl.py --dir /path/to/maps --out reports/2026-12-27-balance-scan.tsv \
      [--limit 50] [--days 28] [--pattern '*_xlmod.h3m']
"""
import argparse
import csv
import fnmatch
import glob
import json
import os
import gzip
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import aisim  # noqa: E402
import day1sim  # noqa: E402

def _find_h3mtxt():
    """Best-effort h3mtxt discovery: $H3MTXT, repo bin/, then sibling builds."""
    env = os.environ.get("H3MTXT")
    if env:
        return env
    cands = []
    # repo-relative (this file is tools/battlesim/scan_xl.py)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cands += [os.path.join(root, "bin", "h3mtxt"),
              os.path.join(root, "bin", "h3mtxt.exe"),
              "/usr/local/bin/h3mtxt"]
    cands += sorted(glob.glob("/home/nick/workspace/*/verify/h3mtxt"))
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0]


DEFAULT_H3MTXT = _find_h3mtxt()

TSV_COLS = ["out", "map", "size", "levels", "difficulty", "difficulty_name",
            "days", "human_colors", "ai_colors", "verdict",
            "strongest_ai_final", "strongest_final",
            "human_best_final", "human_battle_losses", "players_summary"]


def _gunzip_h3m(h3m, dst):
    """RoE maps (format 0x0E) are gzip-wrapped; h3mtxt wants the raw H3M."""
    with gzip.open(h3m, "rb") as src, open(dst, "wb") as out:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)


def h3mtxt_to_json(h3bin, h3m, out_json, tmpdir=None):
    """Run h3mtxt; gzip-compressed (RoE) maps are decompressed first."""
    with open(h3m, "rb") as fp:
        magic = fp.read(2)
    src = h3m
    if magic == b"\x1f\x8b":
        src = os.path.join(
            tmpdir or os.path.dirname(os.path.abspath(h3m)),
            "__gunzip_" + os.path.basename(h3m))
        try:
            _gunzip_h3m(h3m, src)
        except OSError as e:
            return 1, "gunzip failed: %s" % e
    r = subprocess.run([h3bin, src, out_json], capture_output=True, text=True)
    if src != h3m:
        try:
            os.unlink(src)
        except OSError:
            pass
    return r.returncode, (r.stderr or r.stdout or "").strip()


def one_map(h3bin, h3m, days, tmpdir, seed=None):
    """Export h3m -> tmp json, simulate, clean the json, return a TSV row dict."""
    stem = os.path.splitext(os.path.basename(h3m))[0]
    jp = os.path.join(tmpdir, stem + ".json")
    rc, err = h3mtxt_to_json(h3bin, h3m, jp, tmpdir)
    if rc != 0 or not os.path.exists(jp):
        return None, "h3mtxt failed rc=%d: %s" % (rc, err[:200])
    try:
        mi = day1sim.load_map(jp)
        res = aisim.simulate_map(mi, days=days, seed=seed)
    finally:
        try:
            os.unlink(jp)
        except OSError:
            pass
    humans = [c for c, p in res["players"].items() if p["is_human"]]
    ais = [c for c, p in res["players"].items() if not p["is_human"]]
    human_finals = [res["players"][c]["final_strength"] for c in humans]
    human_losses = sum(res["players"][c]["hero_losses"] for c in humans)
    ps = []
    for c, p in res["players"].items():
        ps.append("%s:%s:%s:%.0f:%s" % (
            c, "H" if p["is_human"] else "AI", p["role"] or "-",
            p["final_strength"], p["verdict"]))
    row = {
        "out": os.path.basename(h3m),
        "map": res["map"] or "",
        "size": res["size"],
        "levels": res["levels"],
        "difficulty": res["difficulty"],
        "difficulty_name": res["difficulty_name"],
        "days": res["days"],
        "human_colors": ",".join(humans),
        "ai_colors": ",".join(ais),
        "verdict": res["verdict"]["map"],
        "strongest_ai_final": res["verdict"]["strongest_ai_final"],
        "strongest_final": res["verdict"]["strongest_final"],
        "human_best_final": round(max(human_finals), 1) if human_finals else 0,
        "human_battle_losses": human_losses,
        "players_summary": " ".join(ps),
    }
    return row, ""


def main(argv=None):
    ap = argparse.ArgumentParser(description="Batch aisim over h3m maps -> TSV")
    ap.add_argument("--dir", required=True, help="directory with .h3m files")
    ap.add_argument("--out", required=True, help="output TSV path")
    ap.add_argument("--pattern", default="*_xlmod.h3m")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--h3mtxt", default=os.environ.get("H3MTXT", DEFAULT_H3MTXT))
    ap.add_argument("--seed", default=None)
    ap.add_argument("--errors-out", default=None,
                    help="write per-map errors here (default next to TSV)")
    args = ap.parse_args(argv)
    if not os.path.exists(args.h3mtxt):
        ap.error("h3mtxt not found: %s (pass --h3mtxt or $H3MTXT)" % args.h3mtxt)
    files = sorted(glob.glob(os.path.join(args.dir, "*.h3m")))
    files = [f for f in files if fnmatch.fnmatch(os.path.basename(f), args.pattern)]
    files = files[:args.limit]
    rows = []
    errors = []
    tmpdir = tempfile.mkdtemp(prefix="aisim-scan-")
    try:
        for i, f in enumerate(files):
            row, err = one_map(args.h3mtxt, f, args.days, tmpdir, args.seed)
            if row is None:
                errors.append({"file": os.path.basename(f), "error": err})
                print("ERR %s: %s" % (os.path.basename(f), err), file=sys.stderr)
                continue
            rows.append(row)
            print("[%d/%d] %s -> %s (diff=%s)" % (
                i + 1, len(files), row["out"], row["verdict"],
                row["difficulty_name"]), file=sys.stderr)
    finally:
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=TSV_COLS, delimiter="\t")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    errout = args.errors_out or (args.out + ".errors.json")
    with open(errout, "w", encoding="utf-8") as fp:
        json.dump({"scanned": len(files), "ok": len(rows),
                   "errors": errors}, fp, ensure_ascii=False, indent=1)
    print("wrote %s (%d rows, %d errors)" % (args.out, len(rows), len(errors)),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
