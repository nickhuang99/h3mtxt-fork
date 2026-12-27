#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""damage.py — factor-by-factor port of VCMI's DamageCalculator.cpp.

Derived from VCMI (GNU GPL v2.0-or-later):
  lib/battle/DamageCalculator.cpp   (all functions, line numbers inline)
  lib/battle/CUnitState.cpp         (getMinDamage L722-735, getMaxDamage L730-735,
                                     getAttack L737-756, getDefense L758-777,
                                     getTotalAttacks L715-720, CHealth::damage L201-233)
  lib/battle/CBattleInfoCallback.cpp (battleHasDistancePenalty L2018-2047,
                                     isEnemyUnitWithinSpecifiedRange L2049-2056,
                                     isToReverse L1962-2003,
                                     battleEstimateDamage L1150-1191)
  lib/battle/CUnitState.cpp         (CUnitState::isShooter L542-545)
  lib/constants/NumericConstants.h  (BATTLE_SHOOTING_PENALTY_DISTANCE = 10, L32)
  lib/battle/Unit.cpp               (headDirection L113-128, occupiedHex L190-203)
  config/gameConfig.json L606-612   (attackPointDamageFactor 0.05 / cap 4.0,
                                     defensePointDamageFactor 0.025 / cap 0.7)
  lib/battle/BattleInfo.cpp L622-639 (getActualDamage — the average-of-samples
                                     fallback the engine uses instead of an RNG roll)

Every factor of getAttackFactors() / getDefenseFactors() (DamageCalculator.cpp
L480-512) is present here as its own function with the same name, and every
function cites the VCMI line range it ports.

Zero dependencies (stdlib only).
"""
import math

from . import hexgrid as hx

# gameConfig.json:606-612
ATTACK_FACTOR = 0.05
ATTACK_FACTOR_CAP = 4.0
DEFENSE_FACTOR = 0.025
DEFENSE_FACTOR_CAP = 0.70

# NumericConstants.h:32
BATTLE_SHOOTING_PENALTY_DISTANCE = 10


class DamageConfig:
    """The four tunables read from config/gameConfig.json:606-612."""

    def __init__(self, attack_factor=ATTACK_FACTOR, attack_cap=ATTACK_FACTOR_CAP,
                 defense_factor=DEFENSE_FACTOR, defense_cap=DEFENSE_FACTOR_CAP):
        self.attack_factor = attack_factor
        self.attack_cap = attack_cap
        self.defense_factor = defense_factor
        self.defense_cap = defense_cap


DEFAULT_CONFIG = DamageConfig()


class BonusBag:
    """The subset of VCMI's bonus model that DamageCalculator.cpp reads.

    Each field mirrors one BonusType selector used by the ported functions:

      bonus fields             VCMI selector
      -----------------------  -------------------------------------------------
      always_min_damage        ALWAYS_MINIMUM_DAMAGE      (curse)    L79-89
      always_max_damage        ALWAYS_MAXIMUM_DAMAGE      (bless)    L79-89
      enemy_attack_reduction   ENEMY_ATTACK_REDUCTION     L143-154
      slayer_level             SLAYER                     L156-186
      enemy_defence_reduction  ENEMY_DEFENCE_REDUCTION    L198-208
      general_damage_premy     GENERAL_DAMAGE_PREMY       L226-231
      pct_damage_boost_melee   PERCENTAGE_DAMAGE_BOOST(0) L233-245
      pct_damage_boost_ranged  PERCENTAGE_DAMAGE_BOOST(1) L233-245
      bonus_damage_percentage  BONUS_DAMAGE_PERCENTAGE    L261-269
      jousting                 JOUSTING                   L271-277
      vulnerable_from_back     VULNERABLE_FROM_BACK      L279-286
      hates                    HATE {creature_id: val}    L288-293
      hates_traits             HATES_TRAIT {type: val}    L295-306
      revenge                  REVENGE                    L308-320
      general_damage_reduction_all / _melee / _ranged     L339-360
      no_melee_penalty         NO_MELEE_PENALTY           L362-392
      no_distance_penalty      NO_DISTANCE_PENALTY        L2018-2047
      limited_shooting_range   LIMITED_SHOOTING_RANGE     L2018-2047
      blind_paralysis          GENERAL_ATTACK_REDUCTION   L415-419
      forgetful                FORGETFULL                 L421-441
      petrification           GENERAL_DAMAGE_REDUCTION (spell effect, all) L443-450
      level_spell_immunity     LEVEL_SPELL_IMMUNITY       L452-464
      mind_immunity            MIND_IMMUNITY              L466-478
      damage_received_cap      DAMAGE_RECEIVED_CAP        L544-554
      blocks_retaliation       BLOCKS_RETALIATION         AttackPossibility.cpp L321
      no_retaliation           NO_RETALIATION / SIEGE_WEAPON  CUnitState.cpp L115-134
      additional_retaliation   ADDITIONAL_RETALIATION     CUnitState.cpp L115-134
      unlimited_retaliations   UNLIMITED_RETALIATIONS     CUnitState.cpp L115-134
      add_attacks_melee        ADDITIONAL_ATTACK (melee)  CUnitState.cpp L715-720
      add_attacks_ranged       ADDITIONAL_ATTACK (ranged) CUnitState.cpp L715-720
      primary_attack / primary_defense  PRIMARY_SKILL (hero bonus)
      stack_health             STACK_HEALTH (hero bonus)
      stacks_speed             STACKS_SPEED (hero bonus / haste / slow)
      shots / shots_used       SHOTS
      morale / luck            MORALE / LUCK  (luckyStrike / unluckyStrike flags)
      flag_advanced_air_shield (spell AIR_SHIELD ADVANCED — DamageCalculator.cpp L371-378)
    """

    def __init__(self, **kw):
        # ALWAYS_MINIMUM_DAMAGE / ALWAYS_MAXIMUM_DAMAGE: VCMI uses bonus
        # PRESENCE (size()>0) plus val as an additive modifier (DamageCalculator.cpp
        # L90-120) — basic bless/curse have val 0 yet the bonus exists.
        self.always_min_damage = 0
        self.always_max_damage = 0
        self.always_min_damage_present = False
        self.always_max_damage_present = False
        self.enemy_attack_reduction = 0
        self.slayer_level = None       # int: SLAYER bonus val (0=basic/1/2/3)
        self.enemy_defence_reduction = 0
        self.general_damage_premy = 0
        self.pct_damage_boost_melee = 0
        self.pct_damage_boost_ranged = 0
        self.bonus_damage_percentage = 0
        self.jousting = 0
        self.vulnerable_from_back = 0
        self.hates = {}
        self.hates_traits = {}
        self.revenge = False
        self.general_damage_reduction_all = 0
        self.general_damage_reduction_melee = 0
        self.general_damage_reduction_ranged = 0
        self.general_damage_reduction_all_spell = 0  # petrification
        self.no_melee_penalty = False
        self.no_distance_penalty = False
        self.limited_shooting_range = None
        self.blind_paralysis = 0
        self.forgetful = None
        self.level_spell_immunity = 0
        self.mind_immunity = False
        self.damage_received_cap = 0
        self.blocks_retaliation = False
        self.no_retaliation = False
        self.additional_retaliation = 0
        self.unlimited_retaliations = False
        self.add_attacks_melee = 0
        self.add_attacks_ranged = 0
        self.primary_attack = 0
        self.primary_defense = 0
        self.stack_health = 0
        self.stacks_speed = 0
        self.shots = 0
        self.shots_used = 0
        self.slow_percent = 0
        self.king = 0
        self.flag_advanced_air_shield = False
        for k, v in kw.items():
            if not hasattr(self, k):
                raise AttributeError(k)
            setattr(self, k, v)

    def copy(self):
        b = BonusBag()
        b.__dict__.update(self.__dict__)
        b.hates = dict(self.hates)
        b.hates_traits = dict(self.hates_traits)
        return b


class Combatant:
    """Minimal battle-stack state — everything DamageCalculator reads."""

    def __init__(self, creature, count, side, bonuses=None, unit_id=None):
        self.creature = creature          # dict from creatures.json
        self.max_health = max(1, creature["health"] + (bonuses.stack_health if bonuses else 0))
        per_turn_hp = self.max_health * count
        self.total_hp = per_turn_hp         # available health
        self.base_count = count
        self.side = side
        self.bonuses = bonuses or BonusBag()
        self.unit_id = unit_id
        self.position = hx.INVALID
        self.retaliations_left = self.retaliations_total()
        self.had_turn = False
        self.waited = False
        self.defending = False

    # ---- health (CHealth, CUnitState.cpp L160-300) ----------------------
    @property
    def count(self):
        """CHealth::getCount L282-285."""
        return (self.total_hp + self.max_health - 1) // self.max_health if self.total_hp > 0 else 0

    @property
    def first_hp_left(self):
        """CHealth::getFirstHPleft L287-290: total_hp - max* (count-1)."""
        if self.total_hp <= 0:
            return 0
        rem = self.total_hp % self.max_health
        return self.max_health if rem == 0 else rem

    def alive(self):
        return self.total_hp > 0

    def available_health(self):
        return max(0, self.total_hp)

    def damage(self, amount):
        """CUnitState.cpp damage L871-893 / CHealth::damage L201-233 — returns
        the amount actually applied, clipped to available health."""
        if amount <= 0:
            return 0
        applied = min(amount, self.total_hp)
        self.total_hp -= applied
        return applied

    # ---- stats ----------------------------------------------------------
    def attack(self, ranged):
        """CUnitState::getAttack L737-756 (+ frenzy IN_FRENZY not modelled)."""
        a = self.creature["attack"] + self.bonuses.primary_attack
        return max(0, a)

    def defense(self, ranged):
        """CUnitState::getDefense L758-777."""
        d = self.creature["defense"] + self.bonuses.primary_defense
        return max(0, d)

    def min_damage(self, ranged):
        """CUnitState::getMinDamage L722-728."""
        return self.creature["dmg_min"]

    def max_damage(self, ranged):
        """CUnitState::getMaxDamage L730-735."""
        return self.creature["dmg_max"]

    def is_shooter(self):
        """CUnitState::isShooter L542-545 (shots.total() > 0)."""
        return self.bonuses.shots > 0 or self.creature.get("shooter", False)

    def can_shoot(self):
        """CUnitState::canShoot L537-540: shots.canUse(1) && FORGETFULL <= 1.
        CShots::total L108-114: only SHOTER-bearing stacks have shots."""
        total = self.creature.get("shots", 0) + self.bonuses.shots
        if total <= 0:
            return False
        # CAmmo::canUse (CUnitState.cpp L48-52): available - 1 >= 0
        if total - self.bonuses.shots_used < 1:
            return False
        if self.bonuses.forgetful is not None and self.bonuses.forgetful > 1:
            return False
        return True

    def retaliations_total(self):
        """CRetaliations::total L128-135."""
        if self.bonuses.no_retaliation:
            return 0
        if self.bonuses.unlimited_retaliations:
            return None  # unlimited
        return 1 + self.bonuses.additional_retaliation

    def able_to_retaliate(self):
        """CUnitState::ableToRetaliate L486-490: alive() && counterAttacks.canUse()."""
        if not self.alive():
            return False
        if self.retaliations_total() == 0:
            return False
        if self.retaliations_total() is None:
            return True
        return self.retaliations_left > 0

    def use_retaliation(self):
        if self.retaliations_left is not None:
            self.retaliations_left = max(0, self.retaliations_left - 1)

    def reset_round(self):
        """CUnitState::afterNewRound L908-926 — counterAttacks.reset()."""
        self.retaliations_left = self.retaliations_total()
        self.waited = False
        self.defending = False

    def speed(self, ranged=False):
        """CUnitState::getMovementRange/getInitiative (L591-606): base speed +
        STACKS_SPEED bonuses (haste/slow are PERCENT_TO_ALL applied by the
        engine — encoded already in stacks_speed by the caller)."""
        return max(0, self.creature["speed"] + self.bonuses.stacks_speed)

    def total_attacks(self, ranged):
        """CUnitState::getTotalAttacks L715-720."""
        extra = (self.bonuses.add_attacks_ranged if ranged
                 else self.bonuses.add_attacks_melee)
        return 1 + extra

    def double_wide(self):
        return bool(self.creature.get("double_wide", False))

    def hexes(self, pos=None):
        p = self.position if pos is None else pos
        return hx.unit_hexes(p, self.double_wide(), self.side)


class AttackInfo:
    """BattleAttackInfo.h L24-44."""

    def __init__(self, attacker, defender, charge_distance=0, shooting=False,
                 lucky=False, unlucky=False, death_blow=False, double_damage=False,
                 attacker_pos=None, defender_pos=None):
        self.attacker = attacker
        self.defender = defender
        self.charge_distance = charge_distance
        self.shooting = shooting
        self.lucky = lucky
        self.unlucky = unlucky
        self.death_blow = death_blow
        self.double_damage = double_damage
        self.attacker_pos = attacker_pos if attacker_pos is not None else hx.INVALID
        self.defender_pos = defender_pos if defender_pos is not None else hx.INVALID

    def reverse(self):
        """BattleAttackInfo.cpp L26-33 reverse()."""
        r = AttackInfo(self.defender, self.attacker, 0, False)
        r.defender_pos = self.attacker_pos
        r.attacker_pos = self.defender_pos
        return r


# ===========================================================================
# DamageCalculator.cpp — ported factor by factor
# ===========================================================================

def getBaseDamageSingle(info):
    """DamageCalculator.cpp L27-77.  Returns (min, max); hero min/max damage
    bonuses are not modelled (no hero primary/secondary tables in scope).
    The ARROW_TOWERS branch (L43-56) and the SIEGE_WEAPON/hero-attack branch
    (L58-72) are documented as not ported — see README."""
    min_dmg = info.attacker.min_damage(info.shooting)
    max_dmg = info.attacker.max_damage(info.shooting)
    if min_dmg > max_dmg:
        min_dmg, max_dmg = max_dmg, min_dmg
    return int(min_dmg), int(max_dmg)


def getBaseDamageBlessCurse(info):
    """DamageCalculator.cpp L79-121."""
    b = info.attacker.bonuses
    curse_val = b.always_min_damage
    bless_val = b.always_max_damage
    curse_present = bool(b.always_min_damage_present or curse_val)
    bless_present = bool(b.always_max_damage_present or bless_val)
    curse_bless_additive = bless_val - curse_val
    base_min, base_max = getBaseDamageSingle(info)
    mod_min = max(1, base_min + curse_bless_additive)
    mod_max = max(1, base_max + curse_bless_additive)
    if curse_present and bless_present:
        return mod_min, mod_max
    if curse_present:
        return mod_min, mod_min
    if bless_present:
        return mod_max, mod_max
    return mod_min, mod_max


def getBaseDamageStack(info):
    """DamageCalculator.cpp L123-130: base damage x stack size."""
    count = info.attacker.count
    mn, mx = getBaseDamageBlessCurse(info)
    return mn * count, mx * count


def getActorAttackBase(info):
    """L133-136."""
    return info.attacker.attack(info.shooting)


def getActorAttackIgnored(info):
    """L143-154 — ENEMY_ATTACK_REDUCTION on the defender, rounded down as in
    HotA / h3assist via vstd::divideAndRound."""
    pct = info.defender.bonuses.enemy_attack_reduction
    if pct > 0:
        base = getActorAttackBase(info)
        # vstd::divideAndRound(a, b) = floor(a / b) with rounding?  VCMI comments
        # "using ints so 1.5 for 5 attack is rounded down" → floor division.
        reduction = (base * pct) // 100
        return -min(reduction, base)
    return 0


def getActorAttackSlayer(info):
    """L156-186 — SLAYER bonus against a KING defender."""
    if not info.defender.bonuses.king:
        return 0
    lvl = info.attacker.bonuses.slayer_level
    if lvl is None:
        return 0
    # CSpell::getLevelPower — config/spells/timed.json slayer: val -> spell power
    # (basic=1, advanced=2, expert=3 are the SKILL levels; the bonus val equals
    #  the skill level).  The spell's per-level power comes from the spell JSON;
    #  VCMI's core spell has no explicit "power" for slayer → getLevelPower is 0
    #  unless configured.  Ported faithfully: use SLAYER_LEVEL_POWER table.
    attack_bonus = SLAYER_LEVEL_POWER.get(lvl, 0)
    return attack_bonus


# config/spells/timed.json: slayer has no explicit "power" field → core
# CSpell::power defaults to 0 (CSpellHandler.cpp L330-333).  The "val" of the
# SLAYER bonus is the skill level (0 none / 1 basic / 2 advanced / 3 expert)
# and getLevelPower() reads levelInfo.power (0 in core data).  Kept as a
# table so a modded value can be injected.
SLAYER_LEVEL_POWER = {0: 0, 1: 0, 2: 0, 3: 0}


def getActorAttackEffective(info):
    """L138-141."""
    return getActorAttackBase(info) + getActorAttackSlayer(info) + getActorAttackIgnored(info)


def getTargetDefenseBase(info):
    """L188-191."""
    return info.defender.defense(info.shooting)


def getTargetDefenseIgnored(info):
    """L198-208 — ENEMY_DEFENCE_REDUCTION on the attacker: floor(pct*def)+1."""
    pct = info.attacker.bonuses.enemy_defence_reduction / 100.0
    if pct > 0:
        base = getTargetDefenseBase(info)
        reduction = int(math.floor(pct * base)) + 1
        return -min(reduction, base)
    return 0


def getTargetDefenseEffective(info):
    """L193-196."""
    return getTargetDefenseBase(info) + getTargetDefenseIgnored(info)


def getAttackSkillFactor(info, cfg=DEFAULT_CONFIG):
    """L210-224 — attack point damage factor, capped."""
    adv = getActorAttackEffective(info) - getTargetDefenseEffective(info)
    if adv > 0:
        return min(cfg.attack_factor * adv, cfg.attack_cap)
    return 0.0


def getAttackBlessFactor(info):
    """L226-231."""
    return info.attacker.bonuses.general_damage_premy / 100.0


def getAttackOffenseArcheryFactor(info):
    """L233-245 — PERCENTAGE_DAMAGE_BOOST ranged/melee."""
    if info.shooting:
        return info.attacker.bonuses.pct_damage_boost_ranged / 100.0
    return info.attacker.bonuses.pct_damage_boost_melee / 100.0


def getAttackLuckFactor(info):
    """L247-252."""
    return 1.0 if info.lucky else 0.0


def getAttackDeathBlowFactor(info):
    """L254-259."""
    return 1.0 if info.death_blow else 0.0


def getAttackDoubleDamageFactor(info):
    """L261-269 — BONUS_DAMAGE_PERCENTAGE when doubleDamage flag set."""
    if info.double_damage:
        return info.attacker.bonuses.bonus_damage_percentage / 100.0
    return 0.0


def getAttackJoustingFactor(info):
    """L271-277."""
    if (info.charge_distance > 0
            and info.attacker.bonuses.jousting
            and not info.defender.creature.get("charge_immunity", False)):
        return info.charge_distance * info.attacker.bonuses.jousting / 100.0
    return 0.0


def getAttackFromBackFactor(info):
    """L279-286 — VULNERABLE_FROM_BACK + isToReverse."""
    value = info.defender.bonuses.vulnerable_from_back
    if value == 0:
        return 0.0
    ap = info.attacker_pos if info.attacker_pos != hx.INVALID else info.attacker.position
    dp = info.defender_pos if info.defender_pos != hx.INVALID else info.defender.position
    if hx.is_to_reverse(ap, info.attacker.side, dp,
                        info.defender.double_wide(), info.attacker.double_wide(),
                        info.defender.side):
        return value / 100.0
    return 0.0


def getAttackHateCreatureFactor(info):
    """L288-293 — HATE by creature key."""
    key = info.defender.creature["key"]
    if key not in info.attacker.bonuses.hates:
        return 0.0
    return info.attacker.bonuses.hates[key] / 100.0


def getAttackHateTraitFactor(info):
    """L295-306 — HATES_TRAIT: defender has the trait's BonusType."""
    total = 0
    for trait, val in info.attacker.bonuses.hates_traits.items():
        d = info.defender.bonuses
        if getattr(d, trait, 0):
            total += val
    return total / 100.0


def getAttackRevengeFactor(info):
    """L308-320 — HotA Haspid REVENGE."""
    if info.attacker.bonuses.revenge:
        total = info.attacker.base_count
        cur = info.attacker.available_health()
        hp = info.attacker.max_health
        inner = (total + 1) * hp / (cur + hp) - 1.0
        if inner > 0:
            return math.sqrt(inner)
    return 0.0


def getDefenseSkillFactor(info, cfg=DEFAULT_CONFIG):
    """L322-337 — defense point damage reduction, capped."""
    adv = getTargetDefenseEffective(info) - getActorAttackEffective(info)
    if adv > 0:
        return min(cfg.defense_factor * adv, cfg.defense_cap)
    return 0.0


def getDefenseArmorerFactor(info):
    """L339-345 — GENERAL_DAMAGE_REDUCTION (all) NOT from SPELL_EFFECT."""
    return info.defender.bonuses.general_damage_reduction_all / 100.0


def getDefenseMagicShieldFactor(info):
    """L347-360 — shield / air shield spell: melee or ranged reduction."""
    b = info.defender.bonuses
    if info.shooting:
        return b.general_damage_reduction_ranged / 100.0
    return b.general_damage_reduction_melee / 100.0


def battleHasDistancePenalty(attacker, defender, attacker_pos=None, defender_pos=None):
    """CBattleInfoCallback.cpp L2018-2047."""
    b = attacker.bonuses
    if b.no_distance_penalty:
        return False
    if attacker_pos is None or attacker_pos == hx.INVALID:
        attacker_pos = attacker.position
    if defender_pos is None or defender_pos == hx.INVALID:
        defender_pos = defender.position
    if defender is not None:
        rng = BATTLE_SHOOTING_PENALTY_DISTANCE
        if b.limited_shooting_range is not None:
            rng = b.limited_shooting_range
        # isEnemyUnitWithinSpecifiedRange — any covered hex within range
        for h in defender.hexes(defender.position if defender_pos == hx.INVALID else defender_pos):
            if hx.get_distance(attacker_pos, h) <= rng:
                return False
    else:
        if hx.get_distance(attacker_pos, defender_pos) <= BATTLE_SHOOTING_PENALTY_DISTANCE:
            return False
    return True


def getDefenseRangePenaltiesFactor(info):
    """L362-392 — ranged distance penalty (L364-378) or melee shooter
    penalty (L380-391).  NOTE the VCMI advanced Air Shield check inside the
    shooting branch is an OR on the same 0.5 return: air shield's ACTUAL +50%
    damage reduction arrives through getDefenseMagicShieldFactor; the
    `hasAdvancedAirShield` condition here only widens when 0.5 is returned."""
    if info.shooting:
        ap = info.attacker_pos if info.attacker_pos != hx.INVALID else info.attacker.position
        dp = info.defender_pos if info.defender_pos != hx.INVALID else info.defender.position
        dist_penalty = battleHasDistancePenalty(info.attacker, info.defender, ap, dp)
        if dist_penalty or info.defender.bonuses.flag_advanced_air_shield:
            return 0.5
    else:
        # C++: info.attacker->isShooter() && !NO_MELEE_PENALTY
        if info.attacker.is_shooter() and not info.attacker.bonuses.no_melee_penalty:
            return 0.5
    return 0.0


def getDefenseObstacleFactor(info):
    """L394-406 — wall penalty; no fortifications modelled in field battles
    → battleHasWallPenalty returns false (CBattleInfoCallback.cpp L261-276)."""
    return 0.0


def getDefenseUnluckyFactor(info):
    """L408-413."""
    return 0.5 if info.unlucky else 0.0


def getDefenseBlindParalysisFactor(info):
    """L415-419 — GENERAL_ATTACK_REDUCTION on attacker."""
    return info.attacker.bonuses.blind_paralysis / 100.0


def getDefenseForgetfulnessFactor(info):
    """L421-441 — FORGETFULL on a shooter: basic (val 0/1) halves."""
    if info.shooting:
        f = info.attacker.bonuses.forgetful
        if f is not None and (f == 0 or f == 1):
            return 0.5
    return 0.0


def getDefensePetrificationFactor(info):
    """L443-450 — spell-effect GENERAL_DAMAGE_REDUCTION(all) 50%."""
    return info.defender.bonuses.general_damage_reduction_all_spell / 100.0


def getDefenseMagicFactor(info):
    """L452-464 — Magic Elemental vs LEVEL_SPELL_IMMUNITY >= 5."""
    if info.attacker.creature["key"] == "magicElemental":
        if info.defender.bonuses.level_spell_immunity >= 5:
            return 0.5
    return 0.0


def getDefenseMindFactor(info):
    """L466-478 — Psychic Elemental vs MIND_IMMUNITY."""
    if info.attacker.creature["key"] == "psychicElemental":
        if info.defender.bonuses.mind_immunity:
            return 0.5
    return 0.0


def getAttackFactors(info, cfg=DEFAULT_CONFIG):
    """L480-495 — ORDER IS PART OF THE CONTRACT (additive)."""
    return [
        getAttackSkillFactor(info, cfg),
        getAttackOffenseArcheryFactor(info),
        getAttackBlessFactor(info),
        getAttackLuckFactor(info),
        getAttackJoustingFactor(info),
        getAttackFromBackFactor(info),
        getAttackDeathBlowFactor(info),
        getAttackDoubleDamageFactor(info),
        getAttackHateCreatureFactor(info),
        getAttackHateTraitFactor(info),
        getAttackRevengeFactor(info),
    ]


def getDefenseFactors(info, cfg=DEFAULT_CONFIG):
    """L497-512 — ORDER IS PART OF THE CONTRACT (multiplicative)."""
    return [
        getDefenseSkillFactor(info, cfg),
        getDefenseArmorerFactor(info),
        getDefenseMagicShieldFactor(info),
        getDefenseRangePenaltiesFactor(info),
        getDefenseObstacleFactor(info),
        getDefenseBlindParalysisFactor(info),
        getDefenseUnluckyFactor(info),
        getDefenseForgetfulnessFactor(info),
        getDefensePetrificationFactor(info),
        getDefenseMagicFactor(info),
        getDefenseMindFactor(info),
    ]


def getDamageCap(info):
    """L544-554 — DAMAGE_RECEIVED_CAP: maxHealth * pct / 100."""
    pct = info.defender.bonuses.damage_received_cap
    if pct <= 0:
        return None  # int64 max
    return info.defender.max_health * pct // 100


def getCasualties(damage_dealt, defender):
    """L522-531 — kills caused by a damage amount."""
    if damage_dealt < defender.first_hp_left:
        return 0
    dmg_left = damage_dealt - defender.first_hp_left
    kills_left = dmg_left // defender.max_health
    return min(1 + kills_left, defender.count)


def calculateDmgRange(info, cfg=DEFAULT_CONFIG):
    """L556-595 calculateDmgRange() — returns (dmg_min, dmg_max, kills_min, kills_max)."""
    base_min, base_max = getBaseDamageStack(info)
    attack_factors = getAttackFactors(info, cfg)
    defense_factors = getDefenseFactors(info, cfg)

    attack_total = 1.0
    for f in attack_factors:
        assert f >= 0.0
        attack_total += f

    defense_total = 1.0
    for f in defense_factors:
        assert f >= 0.0
        defense_total *= (1 - min(1.0, f))

    resulting = attack_total * defense_total

    cap = getDamageCap(info)
    dmin = max(1, int(math.floor(base_min * resulting)))
    dmax = max(1, int(math.floor(base_max * resulting)))
    if cap is not None:
        dmin = min(dmin, cap)
        dmax = min(dmax, cap)
    # getCasualties(damageDealt) — defender health *before* the hit (L514-531)
    kmin = getCasualties(dmin, info.defender)
    kmax = getCasualties(dmax, info.defender)
    return dmin, dmax, kmin, kmax


def average_damage(info, cfg=DEFAULT_CONFIG):
    """AttackPossibility.cpp L20-23 averageDmg(range) = (min+max)/2, and the
    engine's getActualDamage (BattleInfo.cpp L622-639) which averages up to 10
    random rolls.  In deterministic mode (no RNG) we use the exact integer
    averageDamage the AI uses for its damage cache (AttackPossibility.cpp L27-31:
    static_cast<float>(averageDmg) / count → per-creature)."""
    dmin, dmax, _, _ = calculateDmgRange(info, cfg)
    return (dmin + dmax) // 2


def estimate_damage(attacker, defender, shooting, cfg=DEFAULT_CONFIG,
                    charge_distance=0, attacker_pos=None, defender_pos=None):
    """CBattleInfoCallback.cpp L1044-1049 battleEstimateDamage(unit, unit,
    movementRange) → BattleAttackInfo(attacker, defender, movementRange, shooting)."""
    info = AttackInfo(attacker, defender, charge_distance, shooting,
                      attacker_pos=attacker_pos, defender_pos=defender_pos)
    return calculateDmgRange(info, cfg)


def estimate_retaliation(attacker, defender, attack_info, cfg=DEFAULT_CONFIG):
    """CBattleInfoCallback.cpp L1150-1191 battleEstimateDamage(bai, &retaliation):
    a melee hit only; the counter-strike is estimated on the defender's state
    after taking the attacker's damage (min/max bracketed separately).
    Returns ((dmg_min, dmg_max), (kills_min, kills_max))."""
    if attack_info.shooting:
        return (0, 0), (0, 0)
    if not defender.able_to_retaliate():
        return (0, 0), (0, 0)
    if attacker.bonuses.blocks_retaliation:
        return (0, 0), (0, 0)
    dmin, dmax = calculateDmgRange(attack_info, cfg)[:2]

    def after(dmg):
        # retaliationAttack = bai.reverse(); attackerState.damage(dmg)
        state = defender
        old = state.total_hp
        state.total_hp = max(0, old - dmg)
        try:
            if state.total_hp <= 0:
                return 0, 0, 0, 0
            rev = attack_info.reverse()
            return calculateDmgRange(rev, cfg)
        finally:
            state.total_hp = old

    a = after(dmin)
    b = after(dmax)
    return ((min(a[0], b[0]), max(a[1], b[1])),
            (min(a[2], b[2]), max(a[3], b[3])))
