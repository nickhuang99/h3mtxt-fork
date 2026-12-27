#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare_feedback.py — compare aisim verdicts against operator/player feedback.

Inputs
------
1. A verdict TSV produced by ``scan_xl.py`` (columns: out, map, verdict, ...) or
   any TSV with ``out`` and ``verdict`` columns.
2. A feedback file (CSV, UTF-8, with header) with at least:
      map              (the .h3m filename, e.g. 1stblood25_xlmod.h3m)
      human_verdict    one of: dead_end | likely_human_loss | balanced_unknown
                       | unknown (player said "can't tell")
   Optional columns: player_color, notes.

Output: a markdown-ish table on stdout + a JSON summary in --out.
Matches are reported per map; a disagreement is a candidate for tuning the
aisim role knobs (see feedback/README.md "反馈驱动调参").

Usage:
  python3 compare_feedback.py <verdict.tsv> <feedback.csv> [--out FILE] [--json]
"""
import argparse
import csv
import json
import os
import sys

VERDICTS = ("dead_end", "likely_human_loss", "balanced_unknown")


def load_tsv(path):
    rows = {}
    with open(path, encoding="utf-8") as fp:
        r = csv.DictReader(fp, delimiter="\t")
        for row in r:
            key = row.get("out") or row.get("map") or row.get("file")
            if not key:
                continue
            rows[key] = row
    return rows


def load_feedback(path):
    out = []
    with open(path, encoding="utf-8") as fp:
        r = csv.DictReader(fp)
        for row in r:
            m = (row.get("map") or "").strip()
            if not m:
                continue
            out.append({
                "map": m,
                "human_verdict": (row.get("human_verdict") or "").strip(),
                "player_color": (row.get("player_color") or "").strip(),
                "notes": (row.get("notes") or "").strip(),
            })
    return out


def compare(tsv_rows, feedback):
    """Return list of comparison records + summary counts."""
    by_map = {}
    for key, row in tsv_rows.items():
        by_map[os.path.basename(key)] = row
        by_map.setdefault(os.path.basename(row.get("map") or ""), row)
    out = []
    agree = disagree = missing = skipped = 0
    for fb in feedback:
        name = os.path.basename(fb["map"])
        row = by_map.get(name)
        if row is None:
            missing += 1
            out.append({"map": fb["map"], "sim": None,
                        "human": fb["human_verdict"], "status": "missing"})
            continue
        sim = row.get("verdict") or row.get("map_verdict") or ""
        human = fb["human_verdict"]
        if human in ("", "unknown") or sim not in VERDICTS:
            skipped += 1
            out.append({"map": fb["map"], "sim": sim, "human": human,
                        "status": "skipped"})
            continue
        if sim == human:
            agree += 1
            status = "agree"
        else:
            disagree += 1
            status = "disagree"
        out.append({"map": fb["map"], "sim": sim, "human": human,
                    "player_color": fb["player_color"],
                    "notes": fb["notes"], "status": status})
    return {"records": out,
            "summary": {"total": len(feedback), "agree": agree,
                        "disagree": disagree, "missing": missing,
                        "skipped": skipped}}


def format_table(res):
    lines = ["map\tsim\thuman\tstatus\tnotes"]
    for r in res["records"]:
        lines.append("%s\t%s\t%s\t%s\t%s" % (
            os.path.basename(r["map"]), r.get("sim") or "-",
            r.get("human") or "-", r["status"], r.get("notes", "")))
    s = res["summary"]
    lines.append("")
    lines.append("total=%d agree=%d disagree=%d missing=%d skipped=%d" % (
        s["total"], s["agree"], s["disagree"], s["missing"], s["skipped"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare aisim TSV verdicts with feedback")
    ap.add_argument("tsv")
    ap.add_argument("feedback")
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = compare(load_tsv(args.tsv), load_feedback(args.feedback))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(format_table(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
