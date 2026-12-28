#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oracle_repeat.py — repeatability / multi-seed probe for the VCMI oracle.

Answers two questions the single-shot matrix cannot:

  1. REPEAT: with the SAME input and the SAME `--seed`, does the VCMI harness
     return the same {winner,rounds,aliveA,aliveB} every time?  (measured:
     NOT always — the harness sets gh->randomizer seed only, while
     CRandomGenerator::getDefault() is a per-thread generator seeded from
     time() — and its XDG map file is rewritten on every run.)
  2. MULTI-SEED: across seeds 1..K, how many distinct results does one cell
     produce, and does the Python deterministic answer lie inside the
     VCMI distribution?
     -> this is what an "expectation / multi-seed" acceptance criterion has
        to be phrased against, instead of a single VCMI run.

Usage:
  python3 tools/vcmi_quickbattle/oracle_repeat.py --out <dir> \
      [--cells 40] [--seeds 5] [--repeats 3] [--seed 20261228]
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

SEEDS = [1, 7, 42, 424242, 20261228]


def probe_cell(cell, vcmi_run, seeds, repeats):
    py = ob.run_python(cell)
    same_seed = []
    for _ in range(repeats):
        vc, err, _dt = ob.run_vcmi(cell, vcmi_run, seeds[0])
        same_seed.append(vc if vc else {"error": err})
    by_seed = {}
    for s in seeds:
        vc, err, _dt = ob.run_vcmi(cell, vcmi_run, s)
        by_seed[str(s)] = vc if vc else {"error": err}
    keys = lambda v: (v.get("winner"), v.get("rounds"), v.get("aliveA"), v.get("aliveB"))  # noqa: E731
    all_runs = [v for v in same_seed if "error" not in v] + \
               [v for v in by_seed.values() if "error" not in v]
    dist = Counter(json.dumps(keys(v)) for v in all_runs)
    distinct = len(dist)
    py_key = json.dumps(keys(py))
    return {
        "id": cell["id"], "category": cell["category"],
        "python": py,
        "same_seed_runs": same_seed,
        "same_seed_distinct": len({json.dumps(keys(v)) for v in same_seed if "error" not in v}),
        "by_seed": by_seed,
        "all_distinct": distinct,
        "distribution": dict(dist),
        "python_in_vcmi_support": py_key in dist,
        "python_winner_in_vcmi_support": any(
            json.loads(k)[0] == py["winner"] for k in dist),
    }


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--vcmi-run", default=ob.DEFAULT_VCMI_RUN)
    p.add_argument("--cells", type=int, default=40)
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--category", default="", help="restrict probe to one category")
    args = p.parse_args(argv)

    matrix = sm.build_matrix(seed=args.seed, target=220)
    if args.category:
        matrix = [c for c in matrix if c["category"] == args.category]
    # spread the sample across categories (every k-th cell)
    step = max(1, len(matrix) // args.cells)
    sample = matrix[::step][:args.cells]
    seeds = SEEDS[:args.seeds]

    os.makedirs(args.out, exist_ok=True)
    rows = []
    for i, cell in enumerate(sample):
        rows.append(probe_cell(cell, args.vcmi_run, seeds, args.repeats))
        if (i + 1) % 10 == 0:
            print("  ... %d/%d" % (i + 1, len(sample)), file=sys.stderr)

    unstable = [r for r in rows if r["same_seed_distinct"] > 1]
    summary = {
        "cells": len(rows),
        "seeds": seeds,
        "repeats_same_seed": args.repeats,
        "same_seed_unstable_cells": len(unstable),
        "same_seed_unstable_ids": [r["id"] for r in unstable],
        "multi_seed_distinct_hist": dict(Counter(r["all_distinct"] for r in rows)),
        "python_exact_in_vcmi_support": sum(1 for r in rows if r["python_in_vcmi_support"]),
        "python_winner_in_vcmi_support": sum(
            1 for r in rows if r["python_winner_in_vcmi_support"]),
        "single_run_matches_python": sum(
            1 for r in rows
            if json.dumps((r["python"]["winner"], r["python"]["rounds"],
                           r["python"]["aliveA"], r["python"]["aliveB"]))
            in r["distribution"]),
    }
    with open(os.path.join(args.out, "repeat.json"), "w", encoding="utf-8") as fp:
        json.dump({"summary": summary, "rows": rows}, fp, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
