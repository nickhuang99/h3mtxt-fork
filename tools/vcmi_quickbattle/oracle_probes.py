#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oracle_probes.py — three small side probes that back the attribution in
tools/vcmi_quickbattle/ORACLE-REPORT.md.  Zero dependencies (stdlib only).

Each probe answers ONE question the matrix alone cannot:

  terrain   Does the harness honour the `terrain` label?  VCMI's battle-only
            map is drawn as TerrainId::DIRT unconditionally
            (patches/vcmi-1.7.5-quickbattle.cpp line 360), so the label is
            expected to have NO causal effect on the result; any difference
            between two runs with different labels is run-to-run noise, not
            terrain.  Measured: same matchup under 8 labels -> identical
            winner/rounds, aliveB jitters by run-to-run RNG (as the repeat
            probe shows for the same label).
  fixed_dmg A cell whose stacks all have dmg_min == dmg_max (peasant 1..1)
            has NO damage roll to randomize; repeated SAME-SEED runs must be
            identical if the engine were deterministic.  Measured spread here
            is therefore NOT the damage RNG — it is the engine's own
            non-determinism (thread-local RNG seeded from time() +
            pointer-ordered containers in BattleAI; see oracle_aslr_probe.py).
  repeat    Same input, same seed, N repeats: how often does the SAME seed
            disagree with itself?  (Oracle repeatability floor.)

Usage:
  python3 tools/vcmi_quickbattle/oracle_probes.py --out <dir> [--runs 10]

Output: <dir>/probes.json  {terrain: {...}, fixed_dmg: {...}, repeat: {...}}
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(os.path.dirname(HERE)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

DEFAULT_VCMI_RUN = "/tmp/vcmi_qb/qb/run.sh"
TERRAINS = ["dirt", "grass", "snow", "swamp", "rough", "sand", "lava",
            "subterra"]
# Three cells spanning shooter / double-wide / plain melee.
TERRAIN_CELLS = [
    ("terr_0", {"sideA": [[2, 6]], "sideB": [[0, 20]]}),
    ("terr_1", {"sideA": [[41, 6]], "sideB": [[83, 20]]}),
    ("terr_2", {"sideA": [[13, 6]], "sideB": [[1, 20]]}),
]
FIXED_DMG_DOC = {"sideA": [[139, 12]], "sideB": [[139, 20]],
                 "heroA": {"attack": 1}}
REPEAT_DOCS = [
    ("naga3_v_nagaQ12", {"sideA": [[38, 3]], "sideB": [[39, 12]]}),
    ("peasant12_v_20_h1", FIXED_DMG_DOC),
    ("angel6_v_halb20", {"sideA": [[13, 6]], "sideB": [[1, 20]]}),
]


def one_run(vcmi_run, doc, seed):
    proc = subprocess.run([vcmi_run, "-", "--seed", str(int(seed))],
                          input=json.dumps(doc), capture_output=True,
                          text=True, timeout=300)
    out = proc.stdout.strip().splitlines()
    if proc.returncode != 0 or not out:
        return {"error": proc.stderr.strip()[:200] or ("rc=%d" % proc.returncode)}
    try:
        d = json.loads(out[-1])
    except Exception as exc:  # noqa: BLE001
        return {"error": "bad json: %s" % exc}
    return {k: d.get(k) for k in ("winner", "rounds", "aliveA", "aliveB")}


def _key(r):
    return json.dumps((r.get("winner"), r.get("rounds"), r.get("aliveA"),
                       r.get("aliveB")))


def probe_terrain(vcmi_run, seed, runs):
    out = {}
    for name, doc in TERRAIN_CELLS:
        by_terr = {}
        for t in TERRAINS:
            d = dict(doc)
            d["terrain"] = t
            res = [one_run(vcmi_run, d, seed) for _ in range(runs)]
            by_terr[t] = res[0] if runs == 1 else {
                "first": res[0],
                "distinct": len({_key(r) for r in res}),
            }
        winners = {t: (v.get("winner") if isinstance(v, dict) and "first" not in v
                       else v["first"].get("winner"))
                   for t, v in by_terr.items()}
        out[name] = {"input": doc, "by_terrain": by_terr,
                     "distinct_winners": sorted(set(winners.values()))}
    return out


def probe_fixed_damage(vcmi_run, seed, runs):
    res = [one_run(vcmi_run, FIXED_DMG_DOC, seed) for _ in range(runs)]
    c = Counter(_key(r) for r in res)
    return {"input": FIXED_DMG_DOC, "seed": seed, "runs": runs,
            "distinct": len(c), "counts": dict(c),
            "note": "peasant dmg_min==dmg_max==1 -> no damage roll; any "
                    "spread is engine non-determinism, not the damage RNG"}


def probe_repeat(vcmi_run, seed, runs):
    out = {}
    for name, doc in REPEAT_DOCS:
        res = [one_run(vcmi_run, doc, seed) for _ in range(runs)]
        c = Counter(_key(r) for r in res)
        out[name] = {"input": doc, "seed": seed, "runs": runs,
                     "distinct": len(c), "counts": dict(c)}
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--vcmi-run", default=DEFAULT_VCMI_RUN)
    p.add_argument("--seed", type=int, default=424242)
    p.add_argument("--runs", type=int, default=10)
    args = p.parse_args(argv)

    doc = {
        "seed": args.seed,
        "runs": args.runs,
        "terrain": probe_terrain(args.vcmi_run, args.seed, 1),
        "fixed_dmg": probe_fixed_damage(args.vcmi_run, args.seed, args.runs),
        "repeat": probe_repeat(args.vcmi_run, args.seed, args.runs),
    }
    summary = {
        "terrain_cells": len(doc["terrain"]),
        "terrain_distinct_winners": {k: v["distinct_winners"]
                                     for k, v in doc["terrain"].items()},
        "fixed_dmg_distinct": doc["fixed_dmg"]["distinct"],
        "repeat_distinct": {k: v["distinct"] for k, v in doc["repeat"].items()},
    }
    doc["summary"] = summary
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "probes.json"), "w", encoding="utf-8") as fp:
        json.dump(doc, fp, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
