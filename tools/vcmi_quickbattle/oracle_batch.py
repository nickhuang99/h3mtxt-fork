#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oracle_batch.py — run the scenario matrix through BOTH the Python
vcmi_quickbattle port and the VCMI 1.7.5 headless quick-combat harness,
record per-cell winner/rounds/aliveA/aliveB, aggregate agreement, and
classify differences.

Zero dependencies (stdlib only).

VCMI side is ALWAYS invoked through the wrapper /tmp/vcmi_qb/qb/run.sh
(the wrapper itself cd's to /tmp/vcmi_qb/build/bin and sets XDG dirs), so the
harness is run exactly as it was built.

Usage:
  python3 tools/vcmi_quickbattle/oracle_batch.py --out <dir> \
      [--vcmi-run /tmp/vcmi_qb/qb/run.sh] [--n 220] [--seed 20261228] \
      [--vcmi-seed 424242] [--repeats 3] [--limit N] [--skip-vcmi]

Outputs inside <dir>:
  matrix.json          the scenario matrix
  results.jsonl        one JSON line per (scenario, repeat) with both sides
  summary.json         agreement stats + attribution tallies
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import battle as vb           # noqa: E402
from tools.vcmi_quickbattle import mechanisms as mech      # noqa: E402
from tools.vcmi_quickbattle import scenario_matrix as sm  # noqa: E402

DEFAULT_VCMI_RUN = "/tmp/vcmi_qb/qb/run.sh"


# ---------------------------------------------------------------- python side
def run_python(cell):
    b = vb.Battle(
        [tuple(x) for x in cell["sideA"]],
        [tuple(x) for x in cell["sideB"]],
        heroA=cell.get("heroA") or None,
        heroB=cell.get("heroB") or None,
        max_rounds=100,
    )
    r = b.run()
    return {"winner": r["winner"], "rounds": r["rounds"],
            "aliveA": r["aliveA"], "aliveB": r["aliveB"]}


# ------------------------------------------------------------------ vcmi side
def vcmi_input(cell):
    """Compact JSON the harness accepts: sideA/sideB/heroA/heroB.

    `terrain` is included so the input is self-describing, but the harness
    draws its battle-only map as TerrainId::DIRT unconditionally (verified in
    patches/vcmi-1.7.5-quickbattle.cpp line 360 and by probe), so the label
    has no effect on the oracle.
    """
    doc = {"sideA": cell["sideA"], "sideB": cell["sideB"]}
    if cell.get("heroA"):
        doc["heroA"] = cell["heroA"]
    if cell.get("heroB"):
        doc["heroB"] = cell["heroB"]
    if cell.get("terrain"):
        doc["terrain"] = cell["terrain"]
    return doc


def run_vcmi(cell, vcmi_run=DEFAULT_VCMI_RUN, vcmi_seed=424242, timeout=300,
             retries=2):
    """Run the harness once (with a retry on a transient harness failure).

    Measured flake: the harness rewrites the shared XDG map
    .../Maps/QuickBattleMode.vmap on EVERY invocation, and once in 259 runs a
    run died with `std::runtime_error: header.json not found` while reading
    that archive back.  A retry recovers it; the flake is reported separately
    in the summary (`vcmi_errors`).
    """
    payload = json.dumps(vcmi_input(cell))
    last_err = None
    for attempt in range(retries + 1):
        t0 = time.time()
        proc = subprocess.run(
            [vcmi_run, "-", "--seed", str(int(vcmi_seed))],
            input=payload, capture_output=True, text=True, timeout=timeout)
        dt = time.time() - t0
        if proc.returncode != 0:
            last_err = proc.stderr.strip()[:400]
            continue
        try:
            doc = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception as exc:  # noqa: BLE001
            last_err = "bad stdout (%s): %s" % (exc, proc.stdout[:300])
            continue
        if "winner" not in doc:
            last_err = "no winner in output: %s" % (proc.stdout[:300],)
            continue
        return {
            "winner": doc["winner"],
            "rounds": doc.get("rounds"),
            "aliveA": doc.get("aliveA"),
            "aliveB": doc.get("aliveB"),
        }, None, dt
    return None, last_err, 0.0


# ----------------------------------------------------------------- comparative
def compare(py, vc):
    """Per-field agreement booleans plus an overall cause list.

    Agreement fields: winner / rounds / alive (both aliveA and aliveB equal —
    "alive" is the strict tuple match; alive_each counts aliveA, aliveB
    separately).
    """
    ak = lambda d: (d.get("aliveA"), d.get("aliveB"))  # noqa: E731
    return {
        "winner": py["winner"] == vc["winner"],
        "rounds": py["rounds"] == vc["rounds"],
        "alive": ak(py) == ak(vc),
        "aliveA": py["aliveA"] == vc["aliveA"],
        "aliveB": py["aliveB"] == vc["aliveB"],
        "joint": (py["winner"] == vc["winner"] and py["rounds"] == vc["rounds"]
                  and ak(py) == ak(vc)),
    }


def classify(cell, py, vc, rng_degenerate=False, rng_spread=None,
             mechanisms=None):
    """Attribute a mismatch to the three buckets.

    Returned list is ordered by priority; the FIRST entry is the primary
    cause:

    * "unimplemented-mechanic:<TYPES>" — the cell uses a creature whose VCMI
      ability the Python port does not model (mechanisms.UNIMPLEMENTED_BY_CREATURE,
      taken from the README's "What is NOT ported" table).  Nothing else can
      be blamed until this is ruled out.
    * "ai-depth" — the cell is RNG-degenerate (every stack has dmg_min ==
      dmg_max, so VCMI's per-strike damage roll is a constant) and carries no
      unimplemented ability, yet the outcome still differs: the difference
      can only come from the decision policy (VCMI BattleAI runs a multi-turn
      HypotheticBattle exchange evaluation; Python is 1-ply greedy).
    * "rng-per-hit-roll" — VCMI rolled damage (dmg_min != dmg_max) and no
      unimplemented ability is involved; Python uses (min+max)//2 per strike.

    A cell can carry several candidate causes; `rng-spread(N)` is appended
    when the same cell returned N distinct VCMI results on a repeated run.
    """
    if py["winner"] == vc["winner"] and py["rounds"] == vc["rounds"] \
            and (py["aliveA"], py["aliveB"]) == (vc["aliveA"], vc["aliveB"]):
        return []
    mech = list(mechanisms or [])
    causes = []
    if mech:
        causes.append("unimplemented-mechanic:" + ",".join(mech))
    if rng_degenerate:
        causes.append("ai-depth")
    else:
        causes.append("rng-per-hit-roll")
    if rng_spread and rng_spread > 1:
        causes.append("rng-spread(%d)" % rng_spread)
    return causes


def primary_cause(causes):
    """The primary bucket label of a cause list ('' when identical)."""
    for c in causes or []:
        if c.startswith("unimplemented-mechanic"):
            return "unimplemented-mechanic"
        if c in ("ai-depth", "rng-per-hit-roll"):
            return c
    return ""


# ------------------------------------------------------------------------ driver
def run_matrix(matrix, out_dir, vcmi_run=DEFAULT_VCMI_RUN, vcmi_seed=424242,
               repeats=1, skip_vcmi=False, progress=True, vcmi_seeds=None):
    """Run every cell on the Python side and (unless skip_vcmi) on the VCMI
    oracle.  `vcmi_seeds` [optional list] runs the oracle once per seed on each
    cell, recording `vcmi_by_seed` and a support set; otherwise `repeats`
    repeat-runs with the single `vcmi_seed` are recorded in `vcmi_repeats`."""
    os.makedirs(out_dir, exist_ok=True)
    results_path = os.path.join(out_dir, "results.jsonl")
    cre = sm.load_creatures()
    rows = []
    with open(results_path, "w", encoding="utf-8") as fp:
        for i, cell in enumerate(matrix):
            py = run_python(cell)
            rng_degenerate = sm.is_rng_degenerate(cell, cre)
            seed_list = list(vcmi_seeds) if vcmi_seeds else []
            vc_rows = []
            by_seed = {}
            errs = []
            if not skip_vcmi:
                if seed_list:
                    for s in seed_list:
                        vc, err, dt = run_vcmi(cell, vcmi_run, s)
                        if err:
                            errs.append("seed %s: %s" % (s, err))
                            continue
                        by_seed[str(s)] = vc
                        vc_rows.append(vc)
                else:
                    for rep in range(repeats):
                        vc, err, dt = run_vcmi(cell, vcmi_run, vcmi_seed)
                        if err:
                            errs.append(err)
                            continue
                        vc_rows.append(vc)
            row = {
                "id": cell["id"], "category": cell["category"],
                "python": py,
                "vcmi": vc_rows[0] if vc_rows else None,
                "vcmi_repeats": vc_rows,
                "rng_degenerate": rng_degenerate,
                "mechanisms": mech.cell_mechanics(cell),
                "errors": errs,
                "input": vcmi_input(cell),
            }
            if by_seed:
                row["vcmi_by_seed"] = by_seed
                keys = {json.dumps(v, sort_keys=True) for v in by_seed.values()}
                row["vcmi_distinct_over_seeds"] = len(keys)
                row["vcmi_support"] = sorted(keys)
                row["python_in_vcmi_support"] = json.dumps(
                    {k: py[k] for k in ("winner", "rounds", "aliveA", "aliveB")},
                    sort_keys=True) in keys
                row["python_winner_in_vcmi_support"] = any(
                    json.loads(k)["winner"] == py["winner"] for k in keys)
            if vc_rows:
                spreads = {json.dumps(v, sort_keys=True) for v in vc_rows}
                row["vcmi_spread"] = len(spreads)
                row["cmp"] = compare(py, vc_rows[0])
                row["causes"] = classify(cell, py, vc_rows[0], rng_degenerate,
                                         len(spreads) if (repeats > 1 or seed_list) else None,
                                         row["mechanisms"])
                row["primary_cause"] = primary_cause(row["causes"])
            rows.append(row)
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            if progress and (i + 1) % 25 == 0:
                print("  ... %d/%d" % (i + 1, len(matrix)), file=sys.stderr)
    return rows


def summarize(rows):
    """Agreement statistics (per field, per category, joint) + attribution."""
    have = [r for r in rows if r.get("cmp")]
    n = len(have)
    if n == 0:
        return {"n": 0, "note": "no vcmi results"}
    keys = ["winner", "rounds", "alive", "aliveA", "aliveB", "joint"]
    overall = {k: sum(1 for r in have if r["cmp"][k]) for k in keys}
    by_cat = {}
    for r in have:
        c = by_cat.setdefault(r["category"], {"n": 0, "winner": 0, "rounds": 0,
                                              "alive": 0, "joint": 0})
        c["n"] += 1
        for k in ("winner", "rounds", "alive", "joint"):
            if r["cmp"][k]:
                c[k] += 1
    rng_degen = [r for r in have if r["rng_degenerate"]]
    rng_var = [r for r in have if not r["rng_degenerate"]]
    def agree(sub):
        if not sub:
            return {"n": 0}
        return {"n": len(sub),
                **{k: sum(1 for r in sub if r["cmp"][k]) for k in keys},
                **{k + "_pct": round(100.0 * sum(1 for r in sub if r["cmp"][k]) / len(sub), 2)
                   for k in keys}}
    causes = {}
    primary = {}
    for r in have:
        for c in r.get("causes") or []:
            causes[c] = causes.get(c, 0) + 1
        pc = r.get("primary_cause") or ("unimplemented-mechanic"
                                        if any(c.startswith("unimplemented-mechanic")
                                               for c in (r.get("causes") or [])) else "")
        primary[pc] = primary.get(pc, 0) + 1
    spread_hist = {}
    for r in have:
        s = r.get("vcmi_spread")
        if s is not None:
            spread_hist[str(s)] = spread_hist.get(str(s), 0) + 1
    errs = sum(len(r.get("errors") or []) for r in rows)
    with_support = [r for r in have if "vcmi_support" in r]
    support_stats = {}
    if with_support:
        support_stats = {
            "n": len(with_support),
            "python_in_vcmi_support": sum(1 for r in with_support if r.get("python_in_vcmi_support")),
            "python_winner_in_vcmi_support": sum(
                1 for r in with_support if r.get("python_winner_in_vcmi_support")),
            "distinct_over_seeds_hist": {
                str(k): sum(1 for r in with_support if r["vcmi_distinct_over_seeds"] == k)
                for k in sorted({r["vcmi_distinct_over_seeds"] for r in with_support})},
        }
    return {
        "n": n,
        "overall": overall,
        "overall_pct": {k: round(100.0 * v / n, 2) for k, v in overall.items()},
        "by_category": by_cat,
        "rng_degenerate_cells": agree(rng_degen),
        "rng_variable_cells": agree(rng_var),
        "cause_tally": causes,
        "primary_cause_tally": primary,
        "vcmi_repeat_spread_histogram": spread_hist,
        "multi_seed_support": support_stats,
        "vcmi_errors": errs,
    }


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--vcmi-run", default=DEFAULT_VCMI_RUN)
    p.add_argument("--n", type=int, default=220)
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--vcmi-seed", type=int, default=424242)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--vcmi-seeds", default="",
                   help="comma-separated seeds: run the oracle once per seed per cell")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--skip-vcmi", action="store_true")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    matrix = sm.build_matrix(seed=args.seed, target=args.n)
    if args.limit:
        matrix = matrix[:args.limit]
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "matrix.json"), "w", encoding="utf-8") as fp:
        json.dump({"seed": args.seed, "summary": sm.summary(matrix),
                   "scenarios": matrix}, fp, ensure_ascii=False, indent=1)

    skip = args.skip_vcmi or not os.path.exists(args.vcmi_run)
    seeds = [int(s) for s in args.vcmi_seeds.split(",") if s.strip()]
    rows = run_matrix(matrix, args.out, args.vcmi_run, args.vcmi_seed,
                      args.repeats, skip, progress=not args.quiet,
                      vcmi_seeds=seeds or None)
    summ = summarize(rows)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as fp:
        json.dump(summ, fp, ensure_ascii=False, indent=1)
    print(json.dumps({k: summ[k] for k in ("n", "overall", "overall_pct",
                                            "cause_tally", "primary_cause_tally")
                      if k in summ}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
