#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""battlesim.py — zero-dependency "quick battle" model for Heroes III (RoE/SoD).

Purpose: a deterministic, auditable approximation of one battle between two
army lists (hero stacks vs neutral stacks / garrisons), for map-balance and
"day 1" estimates.  NOT the game engine — see README.md for scope/limits.

Sources for every rule (H3 wiki mirror: /home/nick/diabloforum/hero3;
VCMI source: /home/nick/workspace/vcmi):

Damage formula (wiki "Damage", Table 1):
  DMG_f = DMG_b x (1 + I1 + I2 + I3 + I4 + I5) x (1-R1)x(1-R2-R3)x(1-R4)x(1-R5)x(1-R6)x(1-R7)x(1-R8)
  (this tool implements only I1, I5, R1, R5; the other terms are 0 here)
  I1 = 0.05 x (A - D)  if A >= D        (wiki Damage Table 1 row I1)
  R1 = 0.025 x (D - A) if D >= A        (wiki Damage Table 1 row R1)
  caps: ADD boosts base damage at most +300% (I1 cap 4.0) and reduces it at
        most 70% (R1 cap 0.70). Wiki "Damage" §"Attack-Defense difference":
        "only up to +300% (400% damage dealt) if ADD is positive, and up to
        -70% (30% damage dealt) if ADD is negative. These limits are reached
        by a positive ADD of +60 and a negative ADD of -28."
        VCMI lib/battle/DamageCalculator.cpp getAttackSkillFactor()/getDefenseSkillFactor();
        config/gameConfig.json attackPointDamageFactor 0.05, attackPointDamageFactorCap 4.0,
        defensePointDamageFactor 0.025, defensePointDamageFactorCap 0.7.
  I5 hate = 0.50 if attacker hates the defender (wiki Damage Table 1 row I5;
        VCMI config/creatures/tower.json "hateBlackDragons" HATE val 50,
        dungeon.json "hateTitans" HATE val 50; DamageCalculator.cpp
        getAttackHateCreatureFactor() returns val/100, added to attackFactorTotal).
  R5 = 0.50 range or melee penalty (wiki Damage Table 1 row R5; VCMI
        DamageCalculator.cpp getDefenseRangePenaltiesFactor()).

Ranged / melee:
  * range penalty: target > 10 hexes -> half damage (wiki "Range_penalty";
    VCMI getDefenseRangePenaltiesFactor -> 0.5 via battleHasDistancePenalty).
    Sharpshooter ignores it (wiki Range_penalty; creature flag ignores_range_penalty).
  * melee penalty: shooter in melee -> half damage unless "no melee penalty"
    (wiki "Melee_penalty"; VCMI getDefenseRangePenaltiesFactor: shooter &&
    !NO_MELEE_PENALTY -> 0.5).
  * double attack: Marksman / Grand Elf shoot twice; their melee is a single
    hit (wiki "Melee_penalty" + "Double_attack").  Crusader / Wolf Raider
    double-attack in melee; the second blow lands right after the defender's
    retaliation (wiki "Double_attack": "execute their second attack right
    after the attacked stack has retaliated").
  * retaliation: once per round; Griffin 2, Royal Griffin unlimited
    (wiki "Retaliation"; VCMI config/creatures/castle.json UNLIMITED_RETALIATIONS).
    A stack with "no enemy retaliation" does not let the defender retaliate
    and does not consume a retaliation (wiki "Retaliation").
  * shots: finite per creature table; after that the shooter melees.

Spells (optional, per side): Haste / Slow / Bless / Curse
  * Haste: speed +3 basic, +5 advanced/expert (wiki "Haste"; VCMI
    config/spells/timed.json "haste" STACKS_SPEED val 3 / 5).
  * Slow: speed x75% basic, x50% advanced/expert, rounded down (wiki "Slow";
    VCMI timed.json "slow" val -25 / -50 PERCENT_TO_ALL).
  * Bless: damage = max (basic) / max+1 (advanced, expert) (wiki "Bless";
    VCMI timed.json "bless" ALWAYS_MAXIMUM_DAMAGE val 0 / 1).
  * Curse: damage = min (basic) / floor(min*0.8)-1 (adv/exp), floor 1
    (wiki "Curse"; VCMI timed.json "curse" ALWAYS_MINIMUM_DAMAGE val 0 / 1).
  Haste/Slow counter each other; Bless/Curse counter each other (wiki pages).

Turn model (documented simplification):
  * every living stack acts once per round in speed order (high -> low; ties:
    side A first, then creature name);
  * distance is one scalar in hexes (start 13); a shooter with shots and
    dist > 0 shoots; a melee stack (or an out-of-shots shooter) closes by its
    speed per round and attacks when dist == 0;
  * target = first living enemy stack (front-most).

Zero dependencies: stdlib only.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE_PATH = os.path.join(HERE, "creatures-by-id.json")

ATTACK_FACTOR = 0.05           # wiki Damage I1; VCMI attackPointDamageFactor
ATTACK_FACTOR_CAP = 4.0        # wiki Damage ADD +300% (+60); VCMI attackPointDamageFactorCap
DEFENSE_FACTOR = 0.025         # wiki Damage R1; VCMI defensePointDamageFactor
DEFENSE_FACTOR_CAP = 0.70      # wiki Damage ADD -70% (-28); VCMI defensePointDamageFactorCap
RANGE_PENALTY_DISTANCE = 10    # wiki Range_penalty: further than 10 hexes
RANGE_PENALTY = 0.5            # wiki Damage R5; VCMI getDefenseRangePenaltiesFactor
MELEE_PENALTY = 0.5            # wiki Melee_penalty; VCMI getDefenseRangePenaltiesFactor
HATE_BONUS = 0.50              # wiki Damage I5; VCMI HATE val 50
START_DISTANCE = 13            # default hex distance between armies at battle start

HASTE_SPEED = {"basic": 3, "advanced": 5, "expert": 5}       # wiki Haste; VCMI timed.json
SLOW_PERCENT = {"basic": 75, "advanced": 50, "expert": 50}   # wiki Slow; VCMI timed.json
BLESS_BONUS = {"basic": 0, "advanced": 1, "expert": 1}       # wiki Bless; VCMI timed.json


class CreatureTable:
    """Loads tools/battlesim/creatures-by-id.json and resolves by id or name."""

    def __init__(self, path=TABLE_PATH):
        with open(path, encoding="utf-8") as fp:
            self.by_id = json.load(fp)
        self._name_index = {}
        for cid, c in self.by_id.items():
            self._name_index.setdefault(c["name"].lower(), []).append(cid)
        for v in self._name_index.values():
            v.sort(key=int)

    def get(self, key):
        return self.by_id[str(self.resolve_id(key))]

    def resolve_id(self, key):
        if isinstance(key, int):
            if str(key) in self.by_id:
                return key
            raise KeyError("unknown creature id: %r" % (key,))
        if isinstance(key, str):
            if key in self.by_id:
                return int(key)
            ids = self._name_index.get(key.lower())
            if ids:
                return int(ids[0])
        raise KeyError("unknown creature: %r" % (key,))


_TABLE = None


def table():
    global _TABLE
    if _TABLE is None:
        _TABLE = CreatureTable()
    return _TABLE


class _View:
    """Creature view with hero attack/defense bonuses applied."""
    __slots__ = ("attack", "defense", "name", "hates")

    def __init__(self, c, attack_bonus=0, defense_bonus=0):
        self.attack = c["attack"] + attack_bonus
        self.defense = c["defense"] + defense_bonus
        self.name = c["name"]
        self.hates = c.get("hates") or []


def _hates(att, dfn):
    """True if the attacker's 'hates' list names the defender (wiki Damage I5)."""
    if not att.hates:
        return False
    dn = dfn.name.lower()
    for h in att.hates:
        h = h.lower().strip()
        if dn in h or (dn.rstrip("s") in h and len(dn.rstrip("s")) > 3):
            return True
        if "giants and titans" in h and dn in ("giant", "titan"):
            return True
        if "angels" in h and dn in ("angel", "archangel"):
            return True
        if "devils" in h and dn in ("devil", "arch devil"):
            return True
    return False


def attack_factor(att, dfn, use_hate=False):
    """(1 + I1 + I5), wiki Damage formula / VCMI getAttackFactors()."""
    add = att.attack - dfn.defense
    i = min(ATTACK_FACTOR * add, ATTACK_FACTOR_CAP) if add > 0 else 0.0
    i5 = HATE_BONUS if (use_hate and _hates(att, dfn)) else 0.0
    return 1.0 + i + i5


def defense_factor(att, dfn):
    """(1 - R1), wiki Damage formula / VCMI getDefenseSkillFactor()."""
    add = dfn.defense - att.attack
    r = min(DEFENSE_FACTOR * add, DEFENSE_FACTOR_CAP) if add > 0 else 0.0
    return 1.0 - r


def per_creature_damage(c, bless=None, curse=None):
    """Average per-creature damage after optional Bless/Curse."""
    dmin, dmax = c["dmg_min"], c["dmg_max"]
    if bless and curse:
        bless = curse = None       # spells counter each other
    if bless:
        return float(dmax + BLESS_BONUS.get(bless, 1 if bless != "basic" else 0))
    if curse:
        if curse == "basic":
            return float(dmin)
        return float(max(1, math.floor(dmin * 0.8) - 1))
    return (dmin + dmax) / 2.0


class Stack:
    """One creature stack in battle."""

    def __init__(self, cid, qty, side, t=None, attack_bonus=0, defense_bonus=0):
        t = t or table()
        self.cid = t.resolve_id(cid)
        self.c = t.get(self.cid)
        self.side = side
        self.qty0 = int(qty)
        self.hp_max = self.c["health"]
        self.hp = float(qty) * self.hp_max
        self.shots = self.c["shots"]
        self.retaliations_max = self.c["retaliations"]  # None = unlimited
        self.retaliations = self.retaliations_max
        self.attack_bonus = attack_bonus
        self.defense_bonus = defense_bonus
        # optional spell effects
        self.haste = None
        self.slow = None
        self.bless = None
        self.curse = None
        self.use_hate = False

    def count(self):
        return int(math.ceil(self.hp / self.hp_max)) if self.hp > 0 else 0

    def reset_round(self):
        self.retaliations = self.retaliations_max

    def can_retaliate(self):
        return self.retaliations is None or self.retaliations > 0

    def use_retaliation(self):
        if self.retaliations is not None:
            self.retaliations -= 1

    def speed(self):
        sp = self.c["speed"]
        haste, slow = self.haste, self.slow
        if haste and slow:
            haste = slow = None
        if haste:
            return sp + HASTE_SPEED.get(haste, 0)
        if slow:
            return int(math.floor(sp * SLOW_PERCENT.get(slow, 100) / 100.0))
        return sp

    def view(self):
        return _View(self.c, self.attack_bonus, self.defense_bonus)


def damage_of(attacker, defender, distance):
    """Damage one strike deals. Returns (damage, is_shot)."""
    ac = attacker.c
    qty = attacker.count()
    if qty <= 0:
        return 0.0, False
    is_shot = bool(ac.get("ranged") and attacker.shots > 0 and distance > 0)
    dmg = qty * per_creature_damage(ac, attacker.bless, attacker.curse)
    av, dv = attacker.view(), defender.view()
    dmg *= attack_factor(av, dv, attacker.use_hate)
    dmg *= defense_factor(av, dv)
    if is_shot:
        if distance > RANGE_PENALTY_DISTANCE and not ac.get("ignores_range_penalty"):
            dmg *= RANGE_PENALTY       # wiki Range_penalty
    else:
        if ac.get("ranged") and not ac.get("no_melee"):
            dmg *= MELEE_PENALTY       # wiki Melee_penalty
    return dmg, is_shot


class Army:
    def __init__(self, stacks_in, side, attack_bonus=0, defense_bonus=0, t=None):
        self.side = side
        self.stacks = []
        for item in stacks_in:
            if isinstance(item, Stack):
                st = item
                st.side = side
                st.attack_bonus = attack_bonus
                st.defense_bonus = defense_bonus
            else:
                cid, qty = item[0], item[1]
                st = Stack(cid, qty, side, t, attack_bonus, defense_bonus)
            self.stacks.append(st)

    def alive(self):
        return [s for s in self.stacks if s.hp > 0]

    def total_qty(self):
        return sum(s.count() for s in self.stacks if s.hp > 0)


def quick_battle(sideA, sideB, dist=START_DISTANCE, rounds=50,
                 heroA=None, heroB=None, spellsA=None, spellsB=None,
                 use_hate=False, verbose=False, log_limit=300):
    """Simulate a battle.

    sideA/sideB : list of (creature_id_or_name, quantity)
    dist        : starting hex distance (default 13)
    rounds      : round cap (exceeding it -> winner='timeout')
    heroA/heroB : {'attack': n, 'defense': n} or None (hero primary skills)
    spellsA/B   : {'haste'|'slow'|'bless'|'curse': 'basic'|'advanced'|'expert'}
    use_hate    : apply the wiki I5 hate bonus (default off: keeps the plain
                  formula; set True for a variant that includes hate).
    Returns dict(winner, rounds, aliveA, aliveB, stacksA, stacksB[, log]).
    """
    t = table()
    hA, hB = heroA or {}, heroB or {}
    A = Army(sideA, "A", hA.get("attack", 0), hA.get("defense", 0), t)
    B = Army(sideB, "B", hB.get("attack", 0), hB.get("defense", 0), t)
    for army, sp in ((A, spellsA), (B, spellsB)):
        sp = sp or {}
        for st in army.stacks:
            st.haste = sp.get("haste")
            st.slow = sp.get("slow")
            st.bless = sp.get("bless")
            st.curse = sp.get("curse")
    for st in A.stacks + B.stacks:
        st.use_hate = bool(use_hate)

    log = []
    r = 0
    while r < rounds and A.alive() and B.alive():
        r += 1
        for st in A.stacks + B.stacks:
            st.reset_round()
        order = sorted([s for s in A.stacks + B.stacks if s.hp > 0],
                       key=lambda s: (-s.speed(), 0 if s.side == "A" else 1,
                                      s.c["name"]))
        for st in order:
            if st.hp <= 0:
                continue
            enemy = B if st.side == "A" else A
            enemies = enemy.alive()
            if not enemies:
                break
            tgt = enemies[0]
            ac = st.c
            can_shoot = bool(ac.get("ranged") and st.shots > 0 and dist > 0)
            if not can_shoot and dist > 0:
                # close distance by this stack's speed
                dist = max(0, dist - st.speed())
                if verbose and len(log) < log_limit:
                    log.append("R%d %s x%d moves -> dist %d" %
                               (r, ac["name"], st.count(), dist))
                if dist > 0:
                    continue
            # a double-attacker makes two strikes (Marksman/Grand Elf shoot
            # twice; Crusader/Wolf Raider melee twice -- wiki Double_attack,
            # "second attack right after the attacked stack has retaliated")
            strikes = 2 if ac.get("double_attack") else 1
            for si in range(strikes):
                if st.hp <= 0 or tgt.hp <= 0:
                    break
                if si == 1 and can_shoot and st.shots <= 0:
                    break
                is_shot = bool(can_shoot and st.shots > 0 and dist > 0)
                dmg, _ = damage_of(st, tgt, dist)
                if dmg <= 0:
                    break
                tgt.hp = max(0.0, tgt.hp - dmg)
                if is_shot:
                    st.shots -= 1
                if verbose and len(log) < log_limit:
                    log.append("R%d %s x%d %s %s x%d: dmg %.1f -> %d left" %
                               (r, ac["name"], st.count(),
                                "shoots" if is_shot else "melee",
                                tgt.c["name"], tgt.count(), dmg, tgt.count()))
                if si == 1 and can_shoot:
                    continue
                # retaliation against melee only (wiki Retaliation)
                if (not is_shot and tgt.hp > 0 and tgt.can_retaliate()
                        and not ac.get("attacker_no_retaliation")):
                    rdmg, _ = damage_of(tgt, st, 0)
                    st.hp = max(0.0, st.hp - rdmg)
                    tgt.use_retaliation()
                    if verbose and len(log) < log_limit:
                        log.append("  retal %s x%d -> %s x%d: dmg %.1f -> %d left"
                                   % (tgt.c["name"], tgt.count(), ac["name"],
                                      st.count(), rdmg, st.count()))
                if not can_shoot and tgt.hp <= 0:
                    break

    aliveA, aliveB = A.total_qty(), B.total_qty()
    if aliveA > 0 and aliveB == 0:
        winner = "A"
    elif aliveB > 0 and aliveA == 0:
        winner = "B"
    elif aliveA == 0 and aliveB == 0:
        winner = "mutual"
    else:
        winner = "timeout"
    res = {
        "winner": winner,
        "rounds": r,
        "aliveA": aliveA,
        "aliveB": aliveB,
        "stacksA": [{"id": s.cid, "name": s.c["name"], "qty": s.count(),
                     "hp": round(s.hp, 1)} for s in A.stacks],
        "stacksB": [{"id": s.cid, "name": s.c["name"], "qty": s.count(),
                     "hp": round(s.hp, 1)} for s in B.stacks],
    }
    if verbose:
        res["log"] = log
    return res


def _selftest():
    """The three hand-calculated cases from the epic acceptance criteria.

    1. 10 Archangel vs 100 Halberdier -> 1 round, A all alive, B gone.
        arch: 10*50 = 500 base; A=30 vs D=5 -> ADD 25 -> 1+0.05*25 = 2.25;
        500*2.25 = 1125 >= 100*10 = 1000 -> Halberdiers all die round 1.
    2. 10 Archer vs 40 Pikeman -> B wins, B left 30.
    3. 20 Titan vs 20 Black Dragon -> 10 rounds, A left 1 (hate off).
    """
    cases = [
        ("10 Archangel vs 100 Halberdier", [(13, 10)], [(1, 100)], 1, "A", 10, 0),
        ("10 Archer vs 40 Pikeman", [(2, 10)], [(0, 40)], None, "B", 0, 30),
        ("20 Titan vs 20 Black Dragon", [(41, 20)], [(83, 20)], 10, "A", 1, 0),
    ]
    ok = True
    for label, a, b, want_rounds, want_w, wa, wb in cases:
        r = quick_battle(a, b, verbose=True)
        good = (r["winner"] == want_w and r["aliveA"] == wa and r["aliveB"] == wb
                and (want_rounds is None or r["rounds"] == want_rounds))
        print("%-38s rounds=%d winner=%s A=%d B=%d %s" %
              (label, r["rounds"], r["winner"], r["aliveA"], r["aliveB"],
               "OK" if good else "MISMATCH"))
        if not good:
            ok = False
            for line in r.get("log", [])[:20]:
                print("   ", line)
    return ok


if __name__ == "__main__":
    import sys
    sys.exit(0 if _selftest() else 1)
