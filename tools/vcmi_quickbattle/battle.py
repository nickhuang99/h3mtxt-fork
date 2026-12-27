#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""battle.py — a full Quick-Battle simulation driven by the ported VCMI logic.

Derived from VCMI (GNU GPL v2.0-or-later):
  AI/BattleAI/PotentialTargets.cpp       (candidate generation L23-85)
  AI/BattleAI/AttackPossibility.cpp      (AttackPossibility::evaluate L316-493,
                                          calculateDamageReduce L216-267, hpFunction L193-208,
                                          damageDiff L178-186, DamageCache L24-34)
  AI/BattleAI/BattleEvaluator.cpp        (best action selection L240-330)
  lib/battle/BattleInfo.cpp              (CMP_stack turn order L987-1013,
                                          getActualDamage L622-639)
  server/battles/BattleActionProcessor.cpp
                                         (doMeleeAttack L240-360, doShootAction L380-462,
                                          makeAttack L1038-1158, applyBattleEffects L1557-1617,
                                          doDefendAction L161-200)
  lib/battle/CBattleInfoCallback.cpp     (battleCanShoot L911-931 / L984-1027,
                                          battleIsUnitBlocked L2143-2154,
                                          battleAdjacentUnits L2156-2170,
                                          getReachability L1695-1710,
                                          battleGetAvailableHexes L624-655)
  lib/battle/CUnitState.cpp              (afterAttack L904-913, afterNewRound L908-926)
  lib/CStack.cpp                         (meleeAttackHexes L232-264)
  lib/battle/BattleLayout.cpp + config/gameConfig.json layouts.default (L624-697)

Turn model (faithful where it matters, simplified where stated):
  * every living stack acts once per round in speed order (CMP_stack: initiative
    desc, ties → attacker side first, then unit slot order, BattleInfo.cpp
    L997-1012).  A stack that WAITS acts again at the end of the same round
    (BattlePhases WAITING phase).
  * deterministic damage: the engine rolls RNG (BattleInfo.cpp L622-639
    getActualDamage averages up to 10 rolls); here we use the same average the
    AI's DamageCache uses — floor(averageDmg(range)) — so results are exact
    integers and reproducible.  No luck / morale rolls.
  * 1-ply greedy BattleAI-style selection: for each candidate action evaluate
    AttackPossibility.damageDiff() and take the best positive one; otherwise
    move as close as possible to the nearest enemy (goTowardsNearest); if it
    cannot move closer, WAIT once then DEFEND.
  * NOT modelled: spells cast during battle (hero spells are applied as
    start-of-battle bonuses), war machines, siege/walls, obstacles, dragon
    breath / three-headed collateral, two-hex attack, creature specials such
    as life drain / fire shield / spells after attack, morale, luck.

Zero dependencies (stdlib only).
"""
import json
import os

from . import hexgrid as hx
from . import damage as dmg

# BattleExchangeVariant.h:65
INEFFECTIVE_SCORE = -100000000

HERE = os.path.dirname(os.path.abspath(__file__))
CREATURES_PATH = os.path.join(HERE, "creatures.json")
_TABLE = None


def table():
    global _TABLE
    if _TABLE is None:
        with open(CREATURES_PATH, encoding="utf-8") as fp:
            _TABLE = json.load(fp)
    return _TABLE


def by_name_or_id(key):
    t = table()
    if isinstance(key, int):
        return t[str(key)]
    s = str(key)
    if s in t:
        return t[s]
    norm = s.lower().replace(" ", "").replace("_", "")
    for c in t.values():
        if c["key"].lower() == norm or c["name"].lower().replace(" ", "") == norm:
            return c
    raise KeyError("unknown creature: %r" % (key,))


def creature_bonuses(creature):
    """Translate creatures.json flags into a BonusBag (VCMI creature abilities)."""
    b = dmg.BonusBag()
    b.no_melee_penalty = bool(creature.get("no_melee_penalty", False))
    b.no_distance_penalty = bool(creature.get("no_distance_penalty", False))
    b.blocks_retaliation = bool(creature.get("blocks_retaliation", False))
    b.additional_retaliation = int(creature.get("additional_retaliation", 0) or 0)
    b.unlimited_retaliations = bool(creature.get("unlimited_retaliations", False))
    b.add_attacks_melee = int(creature.get("add_attacks_melee", 0) or 0)
    b.add_attacks_ranged = int(creature.get("add_attacks_ranged", 0) or 0)
    b.jousting = int(creature.get("jousting", 0) or 0)
    b.enemy_defence_reduction = int(creature.get("enemy_defence_reduction", 0) or 0)
    b.enemy_attack_reduction = int(creature.get("enemy_attack_reduction", 0) or 0)
    # NOTE: CShots::total (CUnitState.cpp L108-114) reads the SHOTS bonus; the
    # creature's base shot count is NOT a bonus field — the engine puts it in
    # creature.get("shots") only.  Do not double-count it in the bonus bag.
    b.shots = 0
    b.level_spell_immunity = int(creature.get("level_spell_immunity", 0) or 0)
    b.mind_immunity = bool(creature.get("mind_immunity", False))
    hates = {}
    for h in creature.get("hates", []):
        # config keys are camelCase (e.g. "blackDragon", "archDevil"); map to keys
        norm = h.replace("_", "").replace(" ", "").lower()
        for c in table().values():
            if c["key"].lower() == norm:
                hates[c["key"]] = 50
        else:
            hates[h] = 50
    b.hates = hates
    return b


SKILL_PCT = {
    # config/skills.json: offence (index 22), archery (index 1), armorer (index 23)
    "offence": {"basic": 10, "advanced": 20, "expert": 30},
    "archery": {"basic": 10, "advanced": 25, "expert": 50},
    "armorer": {"basic": 5, "advanced": 10, "expert": 15},
}

# config/spells/timed.json: haste / slow / bless / curse / shield / airShield / slayer
SPELL_BONUS = {
    "haste": {"basic": 3, "advanced": 5, "expert": 5},
    "slow": {"basic": 25, "advanced": 50, "expert": 50},  # PERCENT_TO_ALL negative
    "bless": {"basic": 0, "advanced": 1, "expert": 1},     # ALWAYS_MAXIMUM_DAMAGE additive
    "curse": {"basic": 0, "advanced": 1, "expert": 1},     # ALWAYS_MINIMUM_DAMAGE additive
    "shield": {"basic": 30, "advanced": 30, "expert": 30},  # GENERAL_DAMAGE_REDUCTION melee
    "airShield": {"basic": 30, "advanced": 30, "expert": 30},
    "slayer": {"basic": 1, "advanced": 2, "expert": 3},
}


def apply_hero_bonuses(bonuses, hero):
    """hero dict: {attack, defense, offence, archery, armorer, luck, morale}
    — attack/defense add to every stack (Primary_skill), the skills add their
    PERCENTAGE_DAMAGE_BOOST / GENERAL_DAMAGE_REDUCTION bonuses."""
    if not hero:
        return
    bonuses.primary_attack += int(hero.get("attack", 0) or 0)
    bonuses.primary_defense += int(hero.get("defense", 0) or 0)
    off = hero.get("offence")
    if off in SKILL_PCT["offence"]:
        bonuses.pct_damage_boost_melee += SKILL_PCT["offence"][off]
    arc = hero.get("archery")
    if arc in SKILL_PCT["archery"]:
        bonuses.pct_damage_boost_ranged += SKILL_PCT["archery"][arc]
    arm = hero.get("armorer")
    if arm in SKILL_PCT["armorer"]:
        bonuses.general_damage_reduction_all += SKILL_PCT["armorer"][arm]


def apply_spells(bonuses, spells):
    """spells: {'haste'|'slow'|'bless'|'curse'|'shield'|'airShield'|'slayer': level}"""
    if not spells:
        return
    if spells.get("haste") and not spells.get("slow"):
        bonuses.stacks_speed += SPELL_BONUS["haste"].get(spells["haste"], 0)
    elif spells.get("slow") and not spells.get("haste"):
        # PERCENT_TO_ALL: applied via a percent field consumed by stack_speed()
        bonuses.slow_percent = SPELL_BONUS["slow"].get(spells["slow"], 0)
    if spells.get("bless"):
        bonuses.always_max_damage += SPELL_BONUS["bless"].get(spells["bless"], 0)
        bonuses.always_max_damage_present = True
    if spells.get("curse"):
        bonuses.always_min_damage += SPELL_BONUS["curse"].get(spells["curse"], 0)
        bonuses.always_min_damage_present = True
    if spells.get("shield"):
        bonuses.general_damage_reduction_melee += SPELL_BONUS["shield"].get(spells["shield"], 0)
    if spells.get("airShield"):
        bonuses.general_damage_reduction_ranged += SPELL_BONUS["airShield"].get(spells["airShield"], 0)
    if spells.get("slayer"):
        bonuses.slayer_level = SPELL_BONUS["slayer"].get(spells["slayer"], 0)


class Stack(dmg.Combatant):
    def __init__(self, creature, count, side, slot, bonuses=None, unit_id=None):
        super().__init__(creature, count, side, bonuses, unit_id)
        self.slot = slot
        self.slow_percent = 0

    def speed(self, ranged=False):
        s = super().speed(ranged)
        if self.bonuses.slow_percent:
            # PERCENT_TO_ALL (timed.json slow: -25% / -50%)
            s = int(s * (100 - self.bonuses.slow_percent) / 100.0)
        return max(0, s)

    def defending_bonus_applied(self):
        """doDefendAction (BattleActionProcessor.cpp L161-200): +20% defense
        PERCENT_TO_ALL, minimum +1 if that changes nothing."""
        old = self.bonuses.primary_defense
        base = self.creature["defense"] + old
        diff = int(base * 1.2) - base
        if diff == 0:
            diff = 1
        return diff

    def apply_defend(self):
        self.defending = True
        base = self.creature["defense"] + self.bonuses.primary_defense
        diff = int(base * 1.2) - base
        if diff == 0:
            diff = 1
        self.bonuses.primary_defense += diff

    def clear_defend(self):
        if not self.defending:
            return
        base = self.creature["defense"] + self.bonuses.primary_defense
        diff = int(base * 1.2) - base
        if diff == 0:
            diff = 1
        self.bonuses.primary_defense -= diff
        self.defending = False


class Battle:
    def __init__(self, sideA, sideB, heroA=None, heroB=None,
                 spellsA=None, spellsB=None, formationA="loose", formationB="loose",
                 max_rounds=100, cfg=None):
        """sideA/sideB: list of (creature_id_or_name, quantity) — up to 7 stacks."""
        self.cfg = cfg or dmg.DEFAULT_CONFIG
        self.max_rounds = max_rounds
        t = table()
        self.stacks = []
        uid = 0
        for side, spec, hero, spells, formation, side_name in (
                (hx.SIDE_ATTACKER, sideA, heroA, spellsA, formationA, "attacker"),
                (hx.SIDE_DEFENDER, sideB, heroB, spellsB, formationB, "defender")):
            positions = hx.default_positions(side_name, len(spec), formation)
            for slot, item in enumerate(spec):
                cid, qty = item[0], int(item[1])
                cre = by_name_or_id(cid)
                b = creature_bonuses(cre)
                apply_hero_bonuses(b, hero)
                apply_spells(b, spells)
                st = Stack(cre, qty, side, slot, b, unit_id=uid)
                st.position = positions[slot]
                self.stacks.append(st)
                uid += 1
        self.round = 0
        self.events = []
        self.round_log = []

    # ---- helpers --------------------------------------------------------
    def alive(self, side=None):
        return [s for s in self.stacks
                if s.alive() and (side is None or s.side == side)]

    def hexes_occupied(self, exclude=None):
        out = []
        for s in self.stacks:
            if not s.alive() or s is exclude:
                continue
            out.extend(s.hexes())
        return out

    def unit_at(self, hex_, exclude=None):
        for s in self.stacks:
            if not s.alive() or s is exclude:
                continue
            if hex_ in s.hexes():
                return s
        return None

    def adjacency(self, stack):
        """battleAdjacentUnits (CBattleInfoCallback.cpp L2156-2170)."""
        sur = set(hx.get_surrounding_hexes(stack.position, stack.double_wide(), stack.side))
        out = []
        for s in self.alive():
            if s is stack:
                continue
            if sur & set(s.hexes()):
                out.append(s)
        return out

    def can_shoot(self, stack):
        """battleCanShoot(stack) L911-931 + CUnitState::canShoot L537-540."""
        if not stack.can_shoot():
            return False
        if stack.bonuses.forgetful is not None and stack.bonuses.forgetful > 1:
            return False
        # battleIsUnitBlocked: any adjacent enemy
        for adj in self.adjacency(stack):
            if adj.side != stack.side:
                return False
        return True

    def can_shoot_target(self, stack, target):
        """battleCanShoot(stack, dest) L984-1027 (limited shooting range)."""
        if not self.can_shoot(stack):
            return False
        if not target.alive():
            return False
        if stack.bonuses.limited_shooting_range is not None:
            rng = stack.bonuses.limited_shooting_range
            if not any(hx.get_distance(stack.position, h) <= rng for h in target.hexes()):
                return False
        return True

    def reachable_hexes(self, stack):
        """getReachability + battleGetAvailableHexes (CBattleInfoCallback.cpp
        L1695-1710, L624-655).  Returns (distances, available list)."""
        acc = hx.build_accessibility(self.hexes_occupied(exclude=stack))
        for h in stack.hexes():
            if hx.is_valid(h):
                acc[h] = hx.E_ACCESSIBLE
        flying = bool(stack.creature.get("flying", False))
        dist, _ = hx.reachability(acc, stack.position, stack.double_wide(),
                                  stack.side, flying=flying,
                                  known_accessible=stack.hexes())
        move = stack.speed()
        avail = hx.available_hexes(dist, move)
        # do not let the stack "move" to its own current hex list
        return dist, avail

    def melee_from(self, attacker, hex_, defender):
        """CStack::isMeleeAttackPossible(attacker, defender, hex)."""
        return hx.is_melee_attack_possible(
            hex_, attacker.double_wide(), attacker.side,
            defender.position, defender.double_wide(), defender.side)

    # ---- AttackPossibility (AttackPossibility.cpp L216-267) -------------
    def hp_function(self, start, end, max_hp):
        rs = start / float(max_hp)
        re_ = end / float(max_hp)
        base = 0.666666
        return (base * (4 - rs - re_)) * (rs - re_) / 2.0

    def calculate_damage_reduce(self, attacker, defender, damage_dealt):
        """AttackPossibility.cpp L216-267 calculateDamageReduce."""
        HEALTH_BOUNTY = 0.5
        KILL_BOUNTY = 0.5
        max_hp = defender.max_health
        avail = defender.first_hp_left + (defender.count - 1) * max_hp
        damage_dealt = min(damage_dealt, avail)
        # getOriginalDamage(defender, attacker) — cached average damage of
        # defender against attacker (no movement/jousting: charge 0)
        enemy_dmg = dmg.average_damage(
            dmg.AttackInfo(defender, attacker, 0,
                           self.can_shoot_target(defender, attacker),
                           attacker_pos=defender.position,
                           defender_pos=attacker.position), self.cfg)
        enemies_killed = damage_dealt // max_hp + (
            1 if damage_dealt % max_hp >= defender.first_hp_left else 0)
        damage_per_enemy = enemy_dmg / float(max(1, defender.count))
        exceeding = damage_dealt % max_hp
        hp_value = float(damage_dealt // max_hp)
        if defender.first_hp_left >= exceeding:
            hp_value += self.hp_function(defender.first_hp_left,
                                         defender.first_hp_left - exceeding, max_hp)
        else:
            hp_value += self.hp_function(defender.first_hp_left, 0, max_hp)
            hp_value += self.hp_function(max_hp,
                                         max_hp + defender.first_hp_left - exceeding, max_hp)
        return damage_per_enemy * (enemies_killed * KILL_BOUNTY + hp_value * HEALTH_BOUNTY)

    # ---- combat resolution (BattleActionProcessor.cpp makeAttack L1038) -
    def resolve_attack(self, attacker, defender, shooting, move_distance=0,
                       from_pos=None, round_no=0):
        """Apply one attack action the way makeAttack/applyBattleEffects do."""
        if from_pos is not None:
            attacker.position = from_pos
        total_attacks = attacker.total_attacks(shooting)
        events = []
        for i in range(total_attacks):
            if not attacker.alive() or not defender.alive():
                break
            charge = move_distance if i == 0 else 0
            info = dmg.AttackInfo(attacker, defender, charge, shooting,
                                  attacker_pos=attacker.position,
                                  defender_pos=defender.position)
            dmin, dmax, _, _ = dmg.calculateDmgRange(info, self.cfg)
            dealt = max(1, (dmin + dmax) // 2) if dmax > 0 else 0
            if shooting:
                attacker.bonuses.shots_used += 1
            if dealt <= 0:
                break
            applied = defender.damage(dealt)
            ev = {
                "round": round_no, "type": "shot" if shooting else "melee",
                "attacker": attacker.creature["name"], "attacker_side": attacker.side,
                "defender": defender.creature["name"], "defender_side": defender.side,
                "damage_min": dmin, "damage_max": dmax, "damage": applied,
                "defender_left": defender.count,
                "defender_hp_left": defender.available_health(),
                "strike": i + 1,
            }
            events.append(ev)
            # retaliation only after the first melee strike (L325-343)
            if (not shooting and i == 0 and defender.alive()
                    and defender.able_to_retaliate()
                    and not attacker.bonuses.blocks_retaliation):
                rinfo = dmg.AttackInfo(defender, attacker, 0, False,
                                       attacker_pos=defender.position,
                                       defender_pos=attacker.position)
                rmin, rmax, _, _ = dmg.calculateDmgRange(rinfo, self.cfg)
                rdealt = max(1, (rmin + rmax) // 2) if rmax > 0 else 0
                defender.use_retaliation()
                if rdealt > 0 and attacker.alive():
                    rapplied = attacker.damage(rdealt)
                    events.append({
                        "round": round_no, "type": "retaliation",
                        "attacker": defender.creature["name"],
                        "attacker_side": defender.side,
                        "defender": attacker.creature["name"],
                        "defender_side": attacker.side,
                        "damage_min": rmin, "damage_max": rmax,
                        "damage": rapplied,
                        "defender_left": attacker.count,
                        "defender_hp_left": attacker.available_health(),
                    })
        self.events.extend(events)
        return events

    # ---- 1-ply evaluation (BattleEvaluator.cpp L240-330) ----------------
    def evaluate_attack(self, stack, target, shooting, hex_=None, move_distance=0):
        """AttackPossibility::evaluate (AttackPossibility.cpp L316-493), single
        target (no collateral / two-hex).  Returns (value, info dict)."""
        info = dmg.AttackInfo(stack, target, move_distance, shooting,
                              attacker_pos=hex_ if hex_ is not None else stack.position,
                              defender_pos=target.position)
        dmin, dmax, _, _ = dmg.calculateDmgRange(info, self.cfg)
        dealt = max(1, (dmin + dmax) // 2) if dmax > 0 else 0
        dealt = min(dealt, target.available_health())
        total = stack.total_attacks(shooting)
        defender_reduce = 0.0
        attacker_reduce = 0.0
        # hypothetical states
        d_state = _clone_state(target)
        a_state = _clone_state(stack)
        for i in range(total):
            if not a_state.alive() or not d_state.alive():
                break
            defender_reduce += self.calculate_damage_reduce(stack, target, dealt)
            d_state.damage(dealt)
            if (not shooting and i == 0 and d_state.able_to_retaliate()
                    and not stack.bonuses.blocks_retaliation and a_state.alive()):
                rinfo = dmg.AttackInfo(target, stack, 0, False,
                                       attacker_pos=target.position,
                                       defender_pos=hex_ if hex_ is not None else stack.position)
                rmin, rmax, _, _ = dmg.calculateDmgRange(rinfo, self.cfg)
                rdealt = max(1, (rmin + rmax) // 2) if rmax > 0 else 0
                rdealt = min(rdealt, a_state.available_health())
                attacker_reduce += self.calculate_damage_reduce(target, stack, rdealt)
                a_state.damage(rdealt)
                d_state.use_retaliation()
        value = defender_reduce - attacker_reduce
        return value, {"target": target, "shooting": shooting, "hex": hex_,
                       "move_distance": move_distance, "value": value,
                       "defender_damage": dealt, "attacker_damage": attacker_reduce}

    def choose_action(self, stack):
        """Best of: shoot / melee (any reachable hex, any enemy) / move toward
        nearest enemy / wait / defend.  Mirrors BattleEvaluator L240-330 with
        1-ply evaluation only (no hypothetical turn simulation)."""
        enemies = [s for s in self.alive() if s.side != stack.side]
        if not enemies:
            return {"type": "none"}
        best = None
        # shooting
        if self.can_shoot(stack):
            for tgt in enemies:
                if not self.can_shoot_target(stack, tgt):
                    continue
                val, meta = self.evaluate_attack(stack, tgt, True)
                if best is None or val > best[0]:
                    best = (val, {"type": "shoot", **meta})
        # melee: from any reachable hex
        dist, avail = self.reachable_hexes(stack)
        best_melee = None
        for tgt in enemies:
            for h in avail:
                if not self.melee_from(stack, h, tgt):
                    continue
                if h == stack.position:
                    md = 0
                else:
                    md = dist[h] if dist[h] < hx.INFINITE_DIST else 0
                val, meta = self.evaluate_attack(stack, tgt, False, hex_=h,
                                                 move_distance=md)
                if (best_melee is None or val > best_melee[0] + 1e-9
                        or (abs(val - best_melee[0]) <= 1e-9
                            and md < best_melee[1]["move_distance"])):
                    best_melee = (val, {"type": "melee", **meta})
        if best_melee is not None and (best is None or best_melee[0] > best[0]):
            best = best_melee
        elif best_melee is not None and abs(best_melee[0] - best[0]) < 1e-9 and \
                best_melee[1]["move_distance"] == 0 and best[1].get("shooting", True):
            # tie between shooting and an in-place melee attack: prefer the
            # melee attack (no shot consumed); VCMI's sort keeps the first
            # equal-valued candidate, and the in-place hex is listed first
            best = best_melee
        # VCMI compares the exchange score against EvaluationResult::INEFFECTIVE_SCORE
        # (BattleExchangeVariant.h L65 = -100000000) — ANY evaluated attack beats
        # waiting, even when its damageDiff is zero or slightly negative.
        if best is not None and best[0] > INEFFECTIVE_SCORE:
            return best[1]
        # cannot attack profitably: move toward nearest enemy (goTowardsNearest)
        if avail:
            nearest = min(enemies, key=lambda e: hx.get_distance(stack.position, e.position))
            tgt_hexes = [h for h in nearest.hexes() if hx.is_valid(h)]
            # candidate adjacent-to-target hexes reachable
            best_hex = None
            for h in avail:
                d = min(hx.get_distance(h, th) for th in tgt_hexes) if tgt_hexes else 999
                if best_hex is None or d < best_hex[0]:
                    best_hex = (d, h)
            cur_d = min(hx.get_distance(stack.position, th) for th in tgt_hexes) if tgt_hexes else 999
            if best_hex and best_hex[1] != stack.position and best_hex[0] < cur_d:
                return {"type": "move", "hex": best_hex[1], "distance": best_hex[0]}
        if not stack.waited:
            return {"type": "wait"}
        return {"type": "defend"}

    # ---- round loop -----------------------------------------------------
    def turn_order(self):
        """CMP_stack (BattleInfo.cpp L987-1013): speed desc; tie → same side by
        slot; different sides → attacker before defender."""
        living = [s for s in self.stacks if s.alive()]
        living.sort(key=lambda s: (-s.speed(), s.side, s.slot))
        return living

    def run(self):
        self.round = 0
        while self.round < self.max_rounds and self.alive(hx.SIDE_ATTACKER) and self.alive(hx.SIDE_DEFENDER):
            self.round += 1
            for s in self.stacks:
                s.reset_round()
                s.waited = False
            waiting = []
            queue = self.turn_order()
            acted = set()
            while queue and self.alive(hx.SIDE_ATTACKER) and self.alive(hx.SIDE_DEFENDER):
                stack = queue.pop(0)
                if not stack.alive() or stack.unit_id in acted:
                    continue
                # UNIT_DEFENDING / STACK_GETS_TURN bonus expires when the
                # stack gets its next turn (BattleActionProcessor.cpp L161-186)
                stack.clear_defend()
                action = self.choose_action(stack)
                self.act(stack, action)
                if action["type"] == "wait":
                    stack.waited = True
                    waiting.append(stack)
                else:
                    acted.add(stack.unit_id)
                if not queue and waiting:
                    queue = waiting
                    waiting = []
            self.round_log.append({"round": self.round})
        a = sum(s.count for s in self.alive(hx.SIDE_ATTACKER))
        b = sum(s.count for s in self.alive(hx.SIDE_DEFENDER))
        if a > 0 and b == 0:
            winner = "A"
        elif b > 0 and a == 0:
            winner = "B"
        elif a == 0 and b == 0:
            winner = "mutual"
        else:
            winner = "timeout"
        return {
            "winner": winner,
            "rounds": self.round,
            "aliveA": a,
            "aliveB": b,
            "stacksA": self.stack_summary(hx.SIDE_ATTACKER),
            "stacksB": self.stack_summary(hx.SIDE_DEFENDER),
            "events": self.events,
        }

    def act(self, stack, action):
        enemies = [s for s in self.alive() if s.side != stack.side]
        if action["type"] == "shoot":
            tgt = action["target"]
            action["target"] = tgt.creature["name"]
            self.resolve_attack(stack, tgt, True, round_no=self.round)
            return
        if action["type"] == "melee":
            tgt = action["target"]
            hex_ = action["hex"]
            md = action["move_distance"]
            action["target"] = tgt.creature["name"]
            if hex_ is not None and hex_ != stack.position:
                stack.position = hex_
            self.resolve_attack(stack, tgt, False, move_distance=md,
                                from_pos=hex_, round_no=self.round)
            return
        if action["type"] == "move":
            stack.position = action["hex"]
            return
        if action["type"] == "defend":
            stack.apply_defend()
            return
        # wait → nothing else

    def stack_summary(self, side):
        return [{"id": s.creature["id"], "name": s.creature["name"],
                 "qty": s.count, "hp": s.available_health(),
                 "pos": s.position} for s in self.stacks if s.side == side]


class _StateProxy:
    """Detached clone for the 1-ply evaluation (CUnitStateDetached)."""

    def __init__(self, src):
        self.creature = src.creature
        self.max_health = src.max_health
        self.total_hp = src.total_hp
        self.base_count = src.base_count
        self.side = src.side
        self.bonuses = src.bonuses
        self.position = src.position
        self.retaliations_left = src.retaliations_left

    @property
    def count(self):
        return (self.total_hp + self.max_health - 1) // self.max_health if self.total_hp > 0 else 0

    @property
    def first_hp_left(self):
        if self.total_hp <= 0:
            return 0
        rem = self.total_hp % self.max_health
        return self.max_health if rem == 0 else rem

    def alive(self):
        return self.total_hp > 0

    def available_health(self):
        return max(0, self.total_hp)

    def damage(self, amount):
        if amount <= 0:
            return 0
        applied = min(amount, self.total_hp)
        self.total_hp -= applied
        return applied

    def able_to_retaliate(self):
        if not self.alive():
            return False
        if self.retaliations_left is None:
            return not self.bonuses.no_retaliation
        return self.retaliations_left > 0 and not self.bonuses.no_retaliation

    def use_retaliation(self):
        if self.retaliations_left is not None:
            self.retaliations_left = max(0, self.retaliations_left - 1)


def _clone_state(src):
    return _StateProxy(src)


def quick_battle(sideA, sideB, heroA=None, heroB=None, spellsA=None, spellsB=None,
                 formationA="loose", formationB="loose", max_rounds=100, cfg=None):
    """Simulate one battle; returns the result dict."""
    b = Battle(sideA, sideB, heroA, heroB, spellsA, spellsB,
               formationA=formationA, formationB=formationB,
               max_rounds=max_rounds, cfg=cfg)
    return b.run()
