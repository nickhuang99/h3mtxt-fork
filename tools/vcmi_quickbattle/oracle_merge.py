#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oracle_merge.py — merge the raw batch outputs (full single-seed run +
multi-seed run + repeat probe) into ONE compact, committable JSON that
ORACLE-REPORT.md cites.

Usage:
  python3 tools/vcmi_quickbattle/oracle_merge.py \
      --full <dir with results.jsonl> --multiseed <dir with results.jsonl> \
      --repeat <dir with repeat.json> --out tools/vcmi_quickbattle/oracle-results.json

Everything is stdlib only.  Re-running the batch scripts and this merge
reproduces the file byte-for-byte (same inputs, same ordering).
"""
import argparse
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load_jsonl(path):
    rows = {}
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if line:
                r = json.loads(line)
                rows[r["id"]] = r
    return rows


def compact_side(side):
    return [[int(c), int(q)] for c, q in side]


def merge(full_dir, multiseed_dir, repeat_dir):
    full = load_jsonl(os.path.join(full_dir, "results.jsonl"))
    ms = load_jsonl(os.path.join(multiseed_dir, "results.jsonl"))
    rep = {}
    if repeat_dir and os.path.exists(os.path.join(repeat_dir, "repeat.json")):
        rep = json.load(open(os.path.join(repeat_dir, "repeat.json"), encoding="utf-8"))

    cells = []
    for cid in sorted(full):
        f = full[cid]
        m = ms.get(cid, {})
        cell = {
            "id": cid,
            "category": f["category"],
            "input": f["input"],
            "python": f["python"],
            "vcmi_single": f.get("vcmi"),
            "cmp_single": f.get("cmp"),
            "rng_degenerate": f["rng_degenerate"],
            "mechanisms": f.get("mechanisms", []),
            "primary_cause": f.get("primary_cause", ""),
        }
        if m:
            cell["vcmi_by_seed"] = m.get("vcmi_by_seed", {})
            cell["vcmi_distinct_over_seeds"] = m.get("vcmi_distinct_over_seeds")
            cell["vcmi_support"] = m.get("vcmi_support", [])
            cell["python_in_vcmi_support"] = m.get("python_in_vcmi_support")
            cell["python_winner_in_vcmi_support"] = m.get("python_winner_in_vcmi_support")
        cells.append(cell)

    summary = {}
    for side, d in (("single_seed", full_dir), ("multi_seed", multiseed_dir)):
        p = os.path.join(d, "summary.json")
        if os.path.exists(p):
            summary[side] = json.load(open(p, encoding="utf-8"))
    doc = {
        "generated_by": "tools/vcmi_quickbattle/oracle_merge.py",
        "matrix": json.load(open(os.path.join(full_dir, "matrix.json"),
                                 encoding="utf-8"))["summary"],
        "summaries": summary,
        "repeat_probe": rep.get("summary") if rep else None,
        "repeat_rows": rep.get("rows") if rep else None,
        "cells": cells,
    }
    return doc


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--full", required=True)
    p.add_argument("--multiseed", required=True)
    p.add_argument("--repeat", default="")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    doc = merge(args.full, args.multiseed, args.repeat)
    with open(args.out, "w", encoding="utf-8") as fp:
        json.dump(doc, fp, ensure_ascii=False, sort_keys=True,
                  separators=(",", ":"))
    print(json.dumps({"cells": len(doc["cells"]),
                      "bytes": os.path.getsize(args.out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
