#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""diff_vs_vcmi.py — run the Python vcmi_quickbattle port and a VCMI headless
quick-combat harness on the SAME scenario matrix and attribute differences.

Usage:
  python3 tools/vcmi_quickbattle/tests/diff_vs_vcmi.py [--vcmi-bin PATH] [--json]
  python3 tools/vcmi_quickbattle/tests/diff_vs_vcmi.py --python-only

VCMI side: tools/vcmi_quickbattle/patches/vcmi-1.7.5-quickbattle.patch adds a
headless `quickbattle` binary to VCMI 1.7.5 (see patches/README.md for build
commands). If the binary is absent the script prints the Python side and marks
VCMI results as "unavailable" (exit 0 only when --allow-missing-vcmi).
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import battle as vb  # noqa: E402

# (name, sideA, sideB, heroA, heroB) using VCMI creature ids from creatures.json
# (0 Pikeman, 1 Halberdier, 2 Archer, 3 Marksman, 13 Archangel, ...)
SCENARIOS = [
    ("10 Archangel vs 100 Halberdier", [(13, 10)], [(1, 100)], {}, {}),
    ("10 Archer vs 40 Pikeman", [(2, 10)], [(0, 40)], {}, {}),
    ("20 Titan vs 20 Black Dragon", [(41, 20)], [(83, 20)], {}, {}),
    ("100 Pikeman vs 100 Pikeman", [(0, 100)], [(0, 100)], {}, {}),
    ("10 Marksman vs 20 Pikeman", [(3, 10)], [(0, 20)], {}, {}),
    ("50 Pikeman vs 25 Archer", [(0, 50)], [(2, 25)], {}, {}),
    ("5 Angel vs 30 Halberdier", [(12, 5)], [(1, 30)], {}, {}),
    ("1 Champion vs 10 Pikeman", [(16, 1)], [(0, 10)], {}, {}),
    ("10 Archangel vs 5 Devil", [(13, 10)], [(54, 5)], {}, {}),
    ("20 Halberdier vs 10 Marksman", [(1, 20)], [(3, 10)], {}, {}),
    ("40 Zombie vs 40 Skeleton", [(18, 40)], [(31, 40)], {}, {}),
    ("10 Centaur vs 10 Wolf Rider", [(10, 10)], [(11, 10)], {}, {}),
]


def run_python(sideA, sideB, heroA, heroB):
    b = vb.Battle(sideA, sideB, heroA=heroA or None, heroB=heroB or None, max_rounds=100)
    r = b.run()
    return {"winner": r["winner"], "rounds": r["rounds"],
            "aliveA": r["aliveA"], "aliveB": r["aliveB"]}


def python_scenario_doc(name, sideA, sideB, heroA, heroB):
    """The JSON the VCMI harness consumes (BattleOnlyModeStartInfo-shaped)."""
    return {
        "name": name,
        "sideA": sideA, "sideB": sideB, "heroA": heroA, "heroB": heroB,
    }


def attribute(py, vc):
    """Classify a py-vs-vcmi difference into the three known causes."""
    causes = []
    if py["winner"] != vc["winner"]:
        causes.append("rng-vs-average/AI-depth")
    if py["rounds"] != vc["rounds"]:
        causes.append("rounds: per-hit RNG vs deterministic average + AI depth")
    if (py["aliveA"], py["aliveB"]) != (vc["aliveA"], vc["aliveB"]):
        causes.append("alive: no spells/war machines/obstacles + rng")
    return causes


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--vcmi-bin", default=os.environ.get("VCMI_QUICKBATTLE_BIN", ""))
    p.add_argument("--json", action="store_true")
    p.add_argument("--python-only", action="store_true")
    p.add_argument("--allow-missing-vcmi", action="store_true")
    args = p.parse_args(argv)

    rows = []
    for name, sideA, sideB, heroA, heroB in SCENARIOS:
        py = run_python(sideA, sideB, heroA, heroB)
        vc = None
        if args.vcmi_bin and not args.python_only and os.path.exists(args.vcmi_bin):
            doc = python_scenario_doc(name, sideA, sideB, heroA, heroB)
            proc = subprocess.run([args.vcmi_bin, "-"], input=json.dumps(doc),
                                  capture_output=True, text=True, timeout=300)
            if proc.returncode == 0:
                vc = json.loads(proc.stdout)
        row = {"name": name, "python": py, "vcmi": vc,
               "attribution": attribute(py, vc) if vc else ["vcmi-unavailable"]}
        rows.append(row)

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print(f"{'scenario':38} {'python(winner/r/alive)':24} {'vcmi(winner/r/alive)':24} attribution")
        for r in rows:
            py = r["python"]
            pys = f"{py['winner']}/{py['rounds']}/{py['aliveA']}+{py['aliveB']}"
            vc = r["vcmi"]
            vcs = f"{vc['winner']}/{vc['rounds']}/{vc['aliveA']}+{vc['aliveB']}" if vc else "-"
            print(f"{r['name']:38} {pys:24} {vcs:24} {'; '.join(r['attribution'])}")

    if not args.python_only and not args.allow_missing_vcmi:
        if not args.vcmi_bin or not os.path.exists(args.vcmi_bin):
            print("VCMI quickbattle binary not found (pass --vcmi-bin or VCMI_QUICKBATTLE_BIN); "
                  "use --python-only / --allow-missing-vcmi to tolerate", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
