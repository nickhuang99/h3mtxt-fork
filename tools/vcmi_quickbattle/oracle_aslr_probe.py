#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oracle_aslr_probe.py — measure whether VCMI's same-seed instability is
caused by address-space randomisation (pointer-ordered containers in
BattleAI) rather than by the damage RNG.

Method: take a handful of cells, and run each one N times with the SAME
`--seed`, once with ASLR on and once under `setarch -R` (ASLR off).  Report
how many distinct results each mode produced.

Source basis for the hypothesis (all read-only, VCMI 1.7.5 tree):
  * lib/battle/CBattleInfoCallback.cpp:1895  getAttackedCreatures returns
    std::pair<std::set<const CStack*>, bool> — iteration order = heap address.
  * AI/BattleAI/AttackPossibility.cpp:386-402 builds affectedUnits from that
    set and applies damage in that order.
  * lib/CRandomGenerator.cpp:47-52  CRandomGenerator::getDefault() is a
    thread_local generator seeded from hash(thread id) * time().
  * patches/vcmi-1.7.5-quickbattle.cpp:420-422 seeds only gh->randomizer,
    after gs->init() has already drawn from the RNG.

Usage:
  python3 tools/vcmi_quickbattle/oracle_aslr_probe.py --out <dir>
      [--runs 6] [--cells 8] [--vcmi-run /tmp/vcmi_qb/qb/run.sh]
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import oracle_batch as ob     # noqa: E402
from tools.vcmi_quickbattle import scenario_matrix as sm  # noqa: E402

PROBE_CELLS = [
    ("peasant100v100", {"sideA": [[0, 100]], "sideB": [[0, 100]]}),
    ("peasant12v20_h1", {"sideA": [[139, 12]], "sideB": [[139, 20]],
                         "heroA": {"attack": 1}}),
    ("angel10vAA10", {"sideA": [[12, 10]], "sideB": [[13, 10]]}),
    ("angel20vNaga20", {"sideA": [[12, 20]], "sideB": [[38, 20]]}),
    ("naga2vNagaQ5", {"sideA": [[38, 2]], "sideB": [[39, 5]]}),
    ("marksman10vPik20", {"sideA": [[3, 10]], "sideB": [[0, 20]]}),
    ("titan5vBD5", {"sideA": [[41, 5]], "sideB": [[83, 5]]}),
    ("naga40vEnchanter40", {"sideA": [[38, 40]], "sideB": [[136, 40]]}),
]


def one_run(vcmi_run, doc, seed, aslr_off):
    cmd = (["setarch", "-R"] if aslr_off else []) + [vcmi_run, "-", "--seed", str(seed)]
    p = subprocess.run(cmd, input=json.dumps(doc), capture_output=True,
                       text=True, timeout=300)
    out = p.stdout.strip().splitlines()
    return out[-1] if out else ("ERR:" + p.stderr.strip()[:120])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--vcmi-run", default=ob.DEFAULT_VCMI_RUN)
    p.add_argument("--runs", type=int, default=6)
    p.add_argument("--seed", type=int, default=424242)
    args = p.parse_args(argv)

    rows = []
    for name, doc in PROBE_CELLS:
        on = Counter(one_run(args.vcmi_run, doc, args.seed, False)
                     for _ in range(args.runs))
        off = Counter(one_run(args.vcmi_run, doc, args.seed, True)
                      for _ in range(args.runs))
        rows.append({
            "name": name, "input": doc, "seed": args.seed,
            "aslr_on_distinct": len(on), "aslr_on": dict(on),
            "aslr_off_distinct": len(off), "aslr_off": dict(off),
        })
    summary = {
        "cells": len(rows), "runs_per_mode": args.runs, "seed": args.seed,
        "aslr_on_distinct_total": sum(r["aslr_on_distinct"] for r in rows),
        "aslr_off_distinct_total": sum(r["aslr_off_distinct"] for r in rows),
        "cells_unstable_aslr_on": sum(1 for r in rows if r["aslr_on_distinct"] > 1),
        "cells_unstable_aslr_off": sum(1 for r in rows if r["aslr_off_distinct"] > 1),
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "aslr_probe.json"), "w", encoding="utf-8") as fp:
        json.dump({"summary": summary, "rows": rows}, fp, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
