#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mechanisms.py — VCMI creature abilities that tools/vcmi_quickbattle does
NOT implement (its README's "What is NOT ported" table), mapped onto the
creature ids of creatures.json.

Source of the mapping: VCMI 1.7.5 `config/creatures/*.json` (read-only tree at
/home/nick/workspace/vcmi), ability `type` fields, filtered to the types the
Python port does not model.  The same VCMI JSON drove `creatures.json`'s
flags, so the ids line up 1:1 (`key` -> `id`).

Why this matters: a mismatch on a cell whose creatures carry an unimplemented
ability cannot be charged to the damage RNG or to AI depth — the Python side
never ran the mechanic at all.  `oracle_batch.classify` consults this table
BEFORE falling back to rng-per-hit-roll / ai-depth.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CREATURES_PATH = os.path.join(HERE, "creatures.json")

# Ability types listed in the README's "What is NOT ported" table.  Note this
# includes LUCK/MORALE (the port has no luck/morale roll at all) and the
# spell-related types (hero spells are disabled in the harness but creature
# SPELLCASTER / SPELL_AFTER_ATTACK still fire).
UNIMPLEMENTED_ABILITY_TYPES = (
    "MORALE", "LUCK", "CASTS", "SPECIFIC_SPELL_POWER", "SPELLCASTER",
    "RANDOM_SPELLCASTER", "ENCHANTER", "LIFE_DRAIN", "FIRE_SHIELD",
    "DEATH_STARE", "SPELL_AFTER_ATTACK", "THREE_HEADED_ATTACK",
    "TWO_HEX_ATTACK_BREATH", "ATTACKS_ALL_ADJACENT", "REBIRTH",
    "RETURN_AFTER_STRIKE", "ACID_BREATH", "FEARFUL", "MAGIC_RESISTANCE",
    "MAGIC_MIRROR", "HP_REGENERATION", "MANA_DRAIN", "SPELL_LIKE_ATTACK",
    "DOUBLE_DAMAGE_CHANCE", "NO_TERRAIN_PENALTY", "SPELL_RESISTANCE_AURA",
    "SPELL_DAMAGE_REDUCTION", "SPELL_IMMUNITY", "SPELL_SCHOOL_IMMUNITY",
    "MORE_DAMAGE_FROM_SPELL", "CREATURE_SPELL_POWER",
    "CHANGES_SPELL_COST_FOR_ALLY", "CHANGES_SPELL_COST_FOR_ENEMY",
    "CATAPULT", "MANA_CHANNELING", "HEALER",
)

# creature id -> [ability types VCMI gives that creature but Python does not
# model].  Extracted from VCMI config/creatures/*.json (see module docstring).
UNIMPLEMENTED_BY_CREATURE = {
    12: ["MORALE"],
    13: ["CASTS", "MORALE", "SPECIFIC_SPELL_POWER", "SPELLCASTER"],
    16: ["MAGIC_RESISTANCE"],
    17: ["MAGIC_RESISTANCE"],
    20: ["CHANGES_SPELL_COST_FOR_ENEMY"],
    21: ["CHANGES_SPELL_COST_FOR_ENEMY"],
    22: ["SPELL_AFTER_ATTACK"],
    23: ["SPELL_AFTER_ATTACK"],
    24: ["SPELL_AFTER_ATTACK", "SPELL_RESISTANCE_AURA"],
    25: ["SPELL_AFTER_ATTACK", "SPELL_RESISTANCE_AURA"],
    26: ["TWO_HEX_ATTACK_BREATH"],
    27: ["TWO_HEX_ATTACK_BREATH"],
    32: ["SPELL_DAMAGE_REDUCTION"],
    33: ["SPELL_DAMAGE_REDUCTION"],
    34: ["CHANGES_SPELL_COST_FOR_ALLY"],
    35: ["CHANGES_SPELL_COST_FOR_ALLY"],
    37: ["CASTS", "RANDOM_SPELLCASTER"],
    43: ["MANA_CHANNELING"],
    45: ["SPELL_LIKE_ATTACK"],
    47: ["THREE_HEADED_ATTACK"],
    51: ["CASTS", "SPECIFIC_SPELL_POWER", "SPELLCASTER"],
    52: ["SPELL_SCHOOL_IMMUNITY"],
    53: ["FIRE_SHIELD", "SPELL_SCHOOL_IMMUNITY"],
    54: ["LUCK"],
    55: ["LUCK"],
    59: ["SPELL_AFTER_ATTACK"],
    60: ["HP_REGENERATION"],
    61: ["HP_REGENERATION", "MANA_DRAIN"],
    63: ["LIFE_DRAIN"],
    64: ["SPELL_LIKE_ATTACK"],
    65: ["SPELL_LIKE_ATTACK"],
    66: ["SPELL_AFTER_ATTACK"],
    67: ["DOUBLE_DAMAGE_CHANCE", "SPELL_AFTER_ATTACK"],
    68: ["MORALE"],
    69: ["MORALE", "SPELL_AFTER_ATTACK"],
    70: ["SPELL_IMMUNITY"],
    71: ["SPELL_IMMUNITY"],
    72: ["RETURN_AFTER_STRIKE"],
    73: ["RETURN_AFTER_STRIKE"],
    76: ["SPELL_AFTER_ATTACK"],
    77: ["SPELL_AFTER_ATTACK"],
    78: ["MORALE"],
    79: ["MORALE"],
    81: ["SPELL_AFTER_ATTACK"],
    82: ["TWO_HEX_ATTACK_BREATH"],
    83: ["TWO_HEX_ATTACK_BREATH"],
    91: ["CASTS", "SPELLCASTER"],
    93: ["SPECIFIC_SPELL_POWER", "SPELL_AFTER_ATTACK"],
    94: ["CATAPULT"],
    95: ["CATAPULT"],
    103: ["DEATH_STARE"],
    104: ["SPELL_AFTER_ATTACK"],
    105: ["SPELL_AFTER_ATTACK"],
    106: ["SPELL_AFTER_ATTACK"],
    107: ["SPELL_AFTER_ATTACK"],
    109: ["SPELL_AFTER_ATTACK"],
    110: ["ATTACKS_ALL_ADJACENT"],
    111: ["ATTACKS_ALL_ADJACENT"],
    112: ["MORE_DAMAGE_FROM_SPELL", "SPELL_IMMUNITY"],
    113: ["MORE_DAMAGE_FROM_SPELL", "SPELL_IMMUNITY"],
    114: ["MORE_DAMAGE_FROM_SPELL", "SPELL_SCHOOL_IMMUNITY"],
    115: ["MORE_DAMAGE_FROM_SPELL", "SPELL_IMMUNITY"],
    116: ["SPELL_DAMAGE_REDUCTION"],
    117: ["SPELL_DAMAGE_REDUCTION"],
    120: ["ATTACKS_ALL_ADJACENT"],
    121: ["ATTACKS_ALL_ADJACENT"],
    123: ["CASTS", "MORE_DAMAGE_FROM_SPELL", "SPELLCASTER", "SPELL_IMMUNITY"],
    125: ["CASTS", "MORE_DAMAGE_FROM_SPELL", "SPELLCASTER", "SPELL_IMMUNITY"],
    127: ["CASTS", "MORE_DAMAGE_FROM_SPELL", "SPELLCASTER", "SPELL_IMMUNITY"],
    129: ["CASTS", "MORE_DAMAGE_FROM_SPELL", "SPELLCASTER", "SPELL_SCHOOL_IMMUNITY"],
    130: ["SPELL_SCHOOL_IMMUNITY", "TWO_HEX_ATTACK_BREATH"],
    131: ["CASTS", "REBIRTH", "SPELL_SCHOOL_IMMUNITY", "TWO_HEX_ATTACK_BREATH"],
    132: ["FEARFUL", "TWO_HEX_ATTACK_BREATH"],
    133: ["MAGIC_RESISTANCE"],
    134: ["CASTS", "CREATURE_SPELL_POWER", "MAGIC_MIRROR", "SPELLCASTER"],
    135: ["ACID_BREATH", "SPELL_AFTER_ATTACK", "TWO_HEX_ATTACK_BREATH"],
    136: ["CASTS", "ENCHANTER"],
    138: ["LUCK"],
    141: ["SPELL_AFTER_ATTACK"],
    142: ["NO_TERRAIN_PENALTY"],
    144: ["HP_REGENERATION"],
}


def cell_mechanics(cell):
    """Return sorted list of unimplemented abilities involved in a matrix cell."""
    found = set()
    for side in ("sideA", "sideB"):
        for cid, _qty in cell[side]:
            for ab in UNIMPLEMENTED_BY_CREATURE.get(int(cid), []):
                found.add(ab)
    return sorted(found)


def cell_creatures_with_mechanics(cell):
    """Ids in this cell that carry an unimplemented ability."""
    out = []
    for side in ("sideA", "sideB"):
        for cid, _qty in cell[side]:
            if int(cid) in UNIMPLEMENTED_BY_CREATURE:
                out.append(int(cid))
    return out


def main(argv=None):
    cre = json.load(open(CREATURES_PATH, encoding="utf-8"))
    missing = [k for k in UNIMPLEMENTED_BY_CREATURE if str(k) not in cre]
    unknown_ab = sorted(
        {a for v in UNIMPLEMENTED_BY_CREATURE.values() for a in v}
        - set(UNIMPLEMENTED_ABILITY_TYPES))
    print(json.dumps({
        "creatures_with_unimplemented_ability": len(UNIMPLEMENTED_BY_CREATURE),
        "ability_types": len(UNIMPLEMENTED_ABILITY_TYPES),
        "ids_missing_from_creatures_json": missing,
        "ability_types_not_in_the_list": unknown_ab,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
