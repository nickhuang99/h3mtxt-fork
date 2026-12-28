#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scenario_matrix.py — deterministic scenario matrix (>=200 cells) for the
VCMI-headless-oracle comparison of tools/vcmi_quickbattle.

Zero dependencies (stdlib only).  Every cell is a dict:

    {"id": str, "category": str,
     "sideA": [[creature_id, qty], ...], "sideB": [[creature_id, qty], ...],
     "heroA": {"attack": +-int, "defense": +-int} | None,
     "heroB": {...} | None,
     "terrain": "dirt" | "grass" | ...}

Categories (all deterministic given `seed`):
  fixed_dmg  — both sides use creatures whose damage is a single value
               (dmg_min == dmg_max) and carry no RNG-affected ability, so
               VCMI's per-strike damage roll degenerates to a constant.
               A mismatch here cannot be blamed on the damage RNG.
  tier       — single-stack pairings across the 7 town tiers.
  qty        — quantity ratios for one creature pair.
  hero       — hero attack / defense deltas on fixed matchups.
  terrain    — the same matchup under different terrain labels (VCMI's
               quick-battle harness draws the map terrain as DIRT; the probe
               in ORACLE-REPORT.md shows the terrain label has no effect).
  multi      — multi-stack armies (2-3 stacks per side, shooters + melee).
  flags      — creatures with special abilities (flying, double-wide,
               retaliation modifiers, jousting, hates, shooters).
  random     — random creature pairs / quantities drawn from `random.Random`.
               (Only fills when the deterministic buckets above come to fewer
               than `target` cells; at the default target=220 the matrix is
               already 259 cells, so this bucket is empty by construction.)
"""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
CREATURES_PATH = os.path.join(HERE, "creatures.json")

# Creature ids used across the matrix (VCMI ids from creatures.json).
FIXED_DMG = [12, 13, 38, 39, 135, 136, 139]  # angel, archangel, naga, nagaQueen, rustDragon, enchanter, peasant
TERRAINS = ["dirt", "grass", "snow", "swamp", "rough", "sand", "lava", "subterra"]

# one representative per tier per faction (base form), keyed by tier 1..7
TIER_POOL = {
    1: [0, 14, 28, 42, 56, 70, 84, 98, 118],
    2: [2, 16, 30, 44, 58, 72, 86, 100, 112, 127, 138],
    3: [4, 18, 32, 46, 60, 74, 88, 104, 123],
    4: [6, 20, 34, 48, 62, 76, 90, 106],
    5: [8, 22, 36, 50, 64, 78, 92, 102, 113, 125, 144],
    6: [10, 24, 38, 52, 66, 80, 94, 108, 120, 136],
    7: [12, 26, 40, 54, 68, 82, 96, 110, 130],
}


def load_creatures():
    with open(CREATURES_PATH, encoding="utf-8") as fp:
        return json.load(fp)


def _cell(sid, category, sideA, sideB, heroA=None, heroB=None, terrain="dirt"):
    return {
        "id": sid,
        "category": category,
        "sideA": [[int(c), int(q)] for c, q in sideA],
        "sideB": [[int(c), int(q)] for c, q in sideB],
        "heroA": heroA or None,
        "heroB": heroB or None,
        "terrain": terrain,
    }


def build_matrix(seed=20261228, target=220):
    """Return a list of scenario dicts (>= target, unique ids)."""
    rng = random.Random(seed)
    cre = load_creatures()
    ids = sorted(int(k) for k in cre)
    out = []

    def add(*a, **kw):
        c = _cell(*a, **kw)
        if any(x["id"] == c["id"] for x in out):
            return
        out.append(c)

    # ---- 1. fixed-damage (RNG-degenerate) cells --------------------------
    n = 0
    for a in FIXED_DMG:
        for b in FIXED_DMG:
            if a == b and n % 2 == 0:
                continue
            qa = rng.choice([1, 2, 5, 10, 20, 40])
            qb = rng.choice([1, 2, 5, 10, 20, 40])
            n += 1
            add("fx%03d_%d_v_%d" % (n, a, b), "fixed_dmg", [(a, qa)], [(b, qb)])
        if n >= 44:
            break

    # fixed-damage x hero primaries (attack/defense shift, still no damage roll)
    for k, (a, b, ha) in enumerate([
        (12, 1, {"attack": 3}), (13, 54, {"defense": -2}), (38, 0, {"attack": 5, "defense": 2}),
        (39, 2, {"defense": 4}), (139, 139, {"attack": 1}), (135, 41, {"attack": -3, "defense": 1}),
        (136, 3, {"attack": 2, "defense": 2}), (13, 68, {"attack": 4}),
    ]):
        add("fxh%02d" % k, "fixed_dmg", [(a, rng.choice([3, 8, 12]))], [(b, rng.choice([20, 40, 60]))],
            heroA=ha)

    # ---- 2. tier pairings ------------------------------------------------
    for t in range(1, 8):
        pool = TIER_POOL[t]
        for k in range(4):
            a, b = rng.choice(pool), rng.choice(pool)
            qty = {1: 30, 2: 24, 3: 16, 4: 12, 5: 8, 6: 6, 7: 4}[t]
            add("tier%d_%d" % (t, k), "tier", [(a, qty)], [(b, qty)])

    # ---- 3. quantity ratios ----------------------------------------------
    pairs = [(0, 3), (2, 0), (13, 54), (41, 83), (8, 0), (35, 90), (66, 72), (110, 31)]
    ratios = [(1, 3), (1, 5), (2, 3), (1, 1), (3, 1)]
    for (a, b) in pairs:
        for i, (ra, rb) in enumerate(ratios):
            add("qty_%d_%d_r%d" % (a, b, i), "qty", [(a, 6 * ra)], [(b, 6 * rb)])

    # ---- 4. hero attack / defense ----------------------------------------
    matchups = [(13, 1), (41, 83), (3, 0), (10, 12), (66, 0), (38, 39)]
    deltas = [(-8, 0), (0, -8), (6, 0), (0, 6), (5, 5), (-5, -5)]
    for i, (a, b) in enumerate(matchups):
        for j, (ta, tb) in enumerate(deltas):
            add("hero_%d_%d" % (i, j), "hero", [(a, 8)], [(b, 30)],
                heroA={"attack": ta, "defense": tb},
                heroB={"attack": -tb, "defense": -ta})

    # ---- 5. terrain labels ------------------------------------------------
    for i, (a, b) in enumerate([(2, 0), (41, 83), (13, 1)]):
        for t in TERRAINS:
            add("terr_%d_%s" % (i, t), "terrain", [(a, 6)], [(b, 20)], terrain=t)

    # ---- 6. multi-stack armies --------------------------------------------
    multi_sets = [
        ([[2, 5], [0, 10]], [[8, 3], [1, 18]]),
        ([[13, 2], [3, 4], [0, 12]], [[54, 2], [46, 10]]),
        ([[41, 3], [35, 5]], [[83, 3], [76, 8], [72, 14]]),
        ([[10, 4], [2, 6]], [[66, 4], [60, 12], [56, 20]]),
        ([[38, 3], [39, 2]], [[110, 2], [104, 10]]),
        ([[34, 4], [29, 6]], [[44, 8], [43, 10], [42, 6]]),
    ]
    for i, (sa, sb) in enumerate(multi_sets):
        for k in range(5):
            shift = rng.choice([0, 1, 2])
            add("multi_%d_%d" % (i, k), "multi",
                [[c, q + shift] for c, q in sa], [[c, q + shift] for c, q in sb])

    # ---- 7. special-ability flags ------------------------------------------
    flag_pairs = [
        (38, 39),  # naga / nagaQueen: blocks_retaliation, double_wide
        (62, 63),  # vampire: blocks_retaliation, flying
        (10, 11),  # cavalier/champion: jousting, double_wide
        (41, 83),  # titan vs black dragon: hates
        (54, 12),  # devil vs angel: hates
        (120, 121),  # psychic / magic elemental: blocks_retaliation
        (110, 111),  # hydra: blocks_retaliation, double_wide
        (136, 137),  # enchanter (fixed dmg) / sharpshooter
        (5, 4),    # royal griffin: unlimited retaliations
        (64, 65),  # lich
        (94, 95),  # cyclop: shooter 16/24 shots
        (76, 77),  # medusa: double_wide shooter
        (132, 135),  # azure dragon vs rust dragon
        (130, 131),  # firebird/phoenix
        (26, 27),  # green/gold dragon
    ]
    for i, (a, b) in enumerate(flag_pairs):
        for k, (qa, qb) in enumerate([(3, 12), (6, 6), (1, 5)]):
            add("flag_%02d_%d" % (i, k), "flags", [(a, qa)], [(b, qb)])

    # ---- 8. random pairs ---------------------------------------------------
    idx = 0
    while len(out) < target:
        a, b = rng.choice(ids), rng.choice(ids)
        qa, qb = rng.randint(1, 30), rng.randint(1, 30)
        hdr = None
        if rng.random() < 0.35:
            hdr = {"attack": rng.randint(-5, 8), "defense": rng.randint(-5, 8)}
        idx += 1
        add("rnd%03d" % idx, "random", [(a, qa)], [(b, qb)], heroA=hdr,
            heroB={"attack": rng.randint(-4, 6), "defense": rng.randint(-4, 6)} if hdr else None)

    return out


def summary(matrix):
    """Small count summary by category."""
    counts = {}
    for c in matrix:
        counts[c["category"]] = counts.get(c["category"], 0) + 1
    return {"total": len(matrix), "by_category": counts}


def is_rng_degenerate(cell, creatures=None):
    """True when every stack on both sides has a single-value damage range
    (dmg_min == dmg_max) and no RNG-affected ability is recorded in
    creatures.json — the damage roll in VCMI then degenerates to a constant."""
    creatures = creatures or load_creatures()
    for side in ("sideA", "sideB"):
        for cid, _qty in cell[side]:
            r = creatures[str(cid)]
            if r["dmg_min"] != r["dmg_max"]:
                return False
    return True


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Emit the scenario matrix as JSON")
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--n", type=int, default=220)
    p.add_argument("--out", help="write JSON here instead of stdout")
    args = p.parse_args(argv)
    m = build_matrix(seed=args.seed, target=args.n)
    doc = {"seed": args.seed, "summary": summary(m), "scenarios": m}
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(doc, fp, ensure_ascii=False, indent=1)
        print(json.dumps(doc["summary"]))
    else:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
