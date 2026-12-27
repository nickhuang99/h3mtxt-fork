#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cli.py — JSON in, per-round events + battle result out.

Usage:
  python3 -m tools.vcmi_quickbattle.cli input.json
  python3 -m tools.vcmi_quickbattle.cli input.json --out result.json
  echo '<json>' | python3 -m tools.vcmi_quickbattle.cli -

Input JSON:
{
  "sideA": [[13, 10]],                  # [(creature_id|name, quantity), ...] max 7
  "sideB": [[1, 100]],
  "heroA": {"attack": 0, "defense": 0},  # optional: +attack/defense,
  "heroB": {...},                        #   also "offence"/"archery"/"armorer":
                                         #   "basic"|"advanced"|"expert"
  "spellsA": {"bless": "basic"},         # optional: haste/slow/bless/curse/
  "spellsB": {...},                      #   shield/airShield/slayer
  "formationA": "loose", "formationB": "loose",   # optional: loose|tight
  "max_rounds": 100
}

Output JSON (stdout):
{
  "winner": "A"|"B"|"mutual"|"timeout",
  "rounds": N,
  "aliveA": <count>, "aliveB": <count>,
  "stacksA": [...], "stacksB": [...],
  "events": [ {round, type, attacker, defender, damage_min, damage_max,
               damage, defender_left, ...}, ... ]
}

Zero dependencies (stdlib only).
"""
import argparse
import json
import sys

from . import battle as battle_mod


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m tools.vcmi_quickbattle.cli",
                               description="VCMI Quick Battle simulator (JSON in → events+result out)")
    p.add_argument("input", help="input JSON file, or '-' for stdin")
    p.add_argument("--out", help="write result JSON to this file instead of stdout")
    args = p.parse_args(argv)

    if args.input == "-":
        spec = json.load(sys.stdin)
    else:
        with open(args.input, encoding="utf-8") as fp:
            spec = json.load(fp)

    sideA = spec.get("sideA") or spec.get("side_a")
    sideB = spec.get("sideB") or spec.get("side_b")
    if not sideA or not sideB:
        print("input JSON must contain non-empty sideA and sideB", file=sys.stderr)
        return 2

    b = battle_mod.Battle(
        sideA, sideB,
        heroA=spec.get("heroA") or spec.get("hero_a"),
        heroB=spec.get("heroB") or spec.get("hero_b"),
        spellsA=spec.get("spellsA") or spec.get("spells_a"),
        spellsB=spec.get("spellsB") or spec.get("spells_b"),
        formationA=spec.get("formationA") or spec.get("formation_a") or "loose",
        formationB=spec.get("formationB") or spec.get("formation_b") or "loose",
        max_rounds=int(spec.get("max_rounds", 100)),
    )
    result = b.run()
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fp:
            fp.write(text + "\n")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
