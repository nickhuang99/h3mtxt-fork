#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""diff_vs_battlesim.py — quantify the differences between
tools/vcmi_quickbattle (VCMI-ported logic) and tools/battlesim (wiki-formula
approximation) on a fixed scenario matrix.

Usage:
  python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py
  python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py --json

Zero dependencies (stdlib only).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))  # repo root
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import battle as vb  # noqa: E402
from tools.battlesim import battlesim as bs  # noqa: E402

SCENARIOS = [
    ("10 Archangel vs 100 Halberdier", [(13, 10)], [(1, 100)], {}),
    ("10 Archer vs 40 Pikeman", [(2, 10)], [(0, 40)], {}),
    ("20 Titan vs 20 Black Dragon", [(41, 20)], [(83, 20)], {}),
    ("100 Pikeman vs 100 Pikeman", [(0, 100)], [(0, 100)], {}),
    ("10 Marksman vs 20 Pikeman", [(3, 10)], [(0, 20)], {}),
    ("10 Crusader vs 30 Pikeman", [(7, 10)], [(0, 30)], {}),
    ("10 Griffin vs 30 Pikeman", [(4, 10)], [(0, 30)], {}),
    ("5 Devil vs 40 Pikeman", [(54, 5)], [(0, 40)], {}),
    ("10 Cavalier vs 30 Pikeman", [(10, 10)], [(0, 30)], {}),
    ("10 Swordsman vs 30 Swordsman", [(6, 10)], [(6, 30)], {}),
    ("10 Monk vs 40 Pikeman", [(8, 10)], [(0, 40)], {}),
    ("10 Titan vs 20 Titan", [(41, 10)], [(41, 20)], {}),
    ("10 Archangel (+hero attack 5) vs 100 Halberdier", [(13, 10)], [(1, 100)],
     {"heroA": {"attack": 5}}),
    ("10 Archer (bless advanced) vs 40 Pikeman", [(2, 10)], [(0, 40)],
     {"spellsA": {"bless": "advanced"}}),
]


def one(label, a, b, kw):
    try:
        vr = vb.quick_battle(a, b, heroA=kw.get("heroA"), heroB=kw.get("heroB"),
                             spellsA=kw.get("spellsA"), spellsB=kw.get("spellsB"))
    except Exception as e:  # noqa: BLE001
        vr = {"winner": "ERROR", "rounds": 0, "aliveA": 0, "aliveB": 0,
              "err": str(e)}
    try:
        br = bs.quick_battle(a, b, heroA=kw.get("heroA"), heroB=kw.get("heroB"),
                             spellsA=kw.get("spellsA"), spellsB=kw.get("spellsB"))
    except Exception as e:  # noqa: BLE001
        br = {"winner": "ERROR", "rounds": 0, "aliveA": 0, "aliveB": 0,
              "err": str(e)}
    return {
        "scenario": label,
        "vcmi": {k: vr.get(k) for k in ("winner", "rounds", "aliveA", "aliveB")},
        "battlesim": {k: br.get(k) for k in ("winner", "rounds", "aliveA", "aliveB")},
        "winner_match": vr.get("winner") == br.get("winner"),
    }


def main():
    rows = [one(*s) for s in SCENARIOS]
    summary = {
        "scenarios": len(rows),
        "winner_match": sum(1 for r in rows if r["winner_match"]),
        "winner_diff": sum(1 for r in rows if not r["winner_match"]),
        "rounds_exact": sum(1 for r in rows
                            if r["vcmi"]["rounds"] == r["battlesim"]["rounds"]),
        "alive_exact": sum(1 for r in rows
                           if r["vcmi"]["aliveA"] == r["battlesim"]["aliveA"]
                           and r["vcmi"]["aliveB"] == r["battlesim"]["aliveB"]),
        "rows": rows,
    }
    if "--json" in sys.argv:
        print(json.dumps(summary, indent=1, ensure_ascii=False))
    else:
        for r in rows:
            v, b = r["vcmi"], r["battlesim"]
            print("%-48s vcmi: %s r%-3d A%-4d B%-4d | battlesim: %s r%-3d A%-4d B%-4d | %s" % (
                r["scenario"], v["winner"], v["rounds"], v["aliveA"], v["aliveB"],
                b["winner"], b["rounds"], b["aliveA"], b["aliveB"],
                "match" if r["winner_match"] else "DIFF"))
        print("\ntotal=%d winner_match=%d winner_diff=%d rounds_exact=%d alive_exact=%d" % (
            summary["scenarios"], summary["winner_match"], summary["winner_diff"],
            summary["rounds_exact"], summary["alive_exact"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
