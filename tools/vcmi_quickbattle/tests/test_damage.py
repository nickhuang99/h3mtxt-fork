#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_damage.py — golden values hand-computed from VCMI's DamageCalculator.cpp.

Every assertion carries the VCMI file:line it was derived from and the
arithmetic done by hand in the comment.

Run:  python3 -m unittest discover -s tools/vcmi_quickbattle/tests
"""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import battle as battle_mod  # noqa: E402
from tools.vcmi_quickbattle import damage as dmg  # noqa: E402


def mk(cid, count, side=0, **bonus):
    cre = battle_mod.by_name_or_id(cid)
    b = battle_mod.creature_bonuses(cre)
    for k, v in bonus.items():
        setattr(b, k, v)
    st = battle_mod.Stack(cre, count, side, 0, b)
    return st


class TestBaseDamage(unittest.TestCase):
    def test_single_damage(self):
        # DamageCalculator.cpp L27-77 getBaseDamageSingle
        pk = mk(0, 1)      # Pikeman dmg 1-3
        q = mk(0, 1, 1)
        self.assertEqual(dmg.getBaseDamageSingle(dmg.AttackInfo(pk, q)), (1, 3))
        ti = mk(41, 1)     # Titan dmg 40-60
        self.assertEqual(dmg.getBaseDamageSingle(dmg.AttackInfo(ti, q)), (40, 60))

    def test_stack_damage(self):
        # L123-130: base * stackSize
        ti = mk(41, 20)
        q = mk(0, 1, 1)
        self.assertEqual(dmg.getBaseDamageStack(dmg.AttackInfo(ti, q)), (800, 1200))

    def test_bless_curse(self):
        # L79-121: val add; presence of curse → min; presence of bless → max
        q = mk(0, 1, 1)
        cases = [
            (dict(), (1, 3)),
            (dict(always_max_damage=0, always_max_damage_present=True), (3, 3)),   # bless basic
            (dict(always_max_damage=1, always_max_damage_present=True), (4, 4)),   # bless adv (+1)
            (dict(always_min_damage=0, always_min_damage_present=True), (1, 1)),   # curse basic
            (dict(always_min_damage=1, always_min_damage_present=True), (1, 1)),   # curse adv: max(1,1-1)=1
            (dict(always_min_damage=1, always_max_damage=1,
                  always_min_damage_present=True,
                  always_max_damage_present=True), (1, 3)),   # both → additive 0 → base unchanged
        ]
        for kw, want in cases:
            p = mk(0, 1, **kw)
            self.assertEqual(dmg.getBaseDamageBlessCurse(dmg.AttackInfo(p, q)), want, kw)

    def test_curse_advanced_titan(self):
        # L90-120: additive = bless_val - curse_val = 0 - 1 = -1; Titan 40-60 → 39
        ti = mk(41, 1, always_min_damage=1, always_min_damage_present=True)
        q = mk(0, 1, 1)
        self.assertEqual(dmg.getBaseDamageBlessCurse(dmg.AttackInfo(ti, q)), (39, 39))

    def test_damage_floor_of_one(self):
        # L96-100: max(1, base + additive)
        p = mk(0, 1, always_min_damage=5, always_min_damage_present=True)
        q = mk(0, 1, 1)
        self.assertEqual(dmg.getBaseDamageBlessCurse(dmg.AttackInfo(p, q)), (1, 1))


class TestSkillFactors(unittest.TestCase):
    def test_attack_skill_factor(self):
        # L210-224: min(0.05*adv, 4.0)
        atk = mk(0, 1, primary_attack=10)   # Pikeman atk 4 -> 14
        dfn = mk(0, 1, 1)                   # Pikeman def 5 -> adv 9
        self.assertAlmostEqual(
            dmg.getAttackSkillFactor(dmg.AttackInfo(atk, dfn)), 0.45)

    def test_attack_cap(self):
        # cap 4.0 (gameConfig.json:608)
        atk = mk(0, 1, primary_attack=200)
        dfn = mk(0, 1, 1)
        self.assertEqual(dmg.getAttackSkillFactor(dmg.AttackInfo(atk, dfn)), 4.0)

    def test_defense_skill_factor(self):
        # L322-337: min(0.025*adv, 0.7)
        atk = mk(0, 1)
        dfn = mk(0, 1, 1, primary_defense=10)  # def 5 -> 15, adv 15-4=11
        self.assertAlmostEqual(
            dmg.getDefenseSkillFactor(dmg.AttackInfo(atk, dfn)), 0.275)

    def test_defense_cap(self):
        atk = mk(0, 1)
        dfn = mk(0, 1, 1, primary_defense=200)
        self.assertEqual(dmg.getDefenseSkillFactor(dmg.AttackInfo(atk, dfn)), 0.70)

    def test_attack_reduction(self):
        # L143-154: -(base * pct // 100)
        atk = mk(0, 1)                     # base attack 4
        dfn = mk(0, 1, 1, enemy_attack_reduction=50)
        self.assertEqual(dmg.getActorAttackIgnored(dmg.AttackInfo(atk, dfn)), -2)
        self.assertEqual(dmg.getActorAttackEffective(dmg.AttackInfo(atk, dfn)), 2)

    def test_defence_reduction(self):
        # L198-208: -(floor(pct*def)+1)
        atk = mk(0, 1, enemy_defence_reduction=40)   # Pikeman def 5: floor(2)+1=3
        dfn = mk(0, 1, 1)
        self.assertEqual(dmg.getTargetDefenseIgnored(dmg.AttackInfo(atk, dfn)), -3)
        self.assertEqual(dmg.getTargetDefenseEffective(dmg.AttackInfo(atk, dfn)), 2)

    def test_damage_reduction_clamped(self):
        # L204: -min(reduction, base)
        atk = mk(0, 1, enemy_defence_reduction=1000)
        dfn = mk(0, 1, 1)
        self.assertEqual(dmg.getTargetDefenseIgnored(dmg.AttackInfo(atk, dfn)), -5)
        self.assertEqual(dmg.getTargetDefenseEffective(dmg.AttackInfo(atk, dfn)), 0)


class TestAttackBonusFactors(unittest.TestCase):
    def test_offence_archery(self):
        # L233-245: PERCENTAGE_DAMAGE_BOOST melee (0) / ranged (1)
        a = mk(0, 1, pct_damage_boost_melee=30, pct_damage_boost_ranged=50)
        d = mk(0, 1, 1)
        self.assertAlmostEqual(
            dmg.getAttackOffenseArcheryFactor(dmg.AttackInfo(a, d, 0, False)), 0.30)
        self.assertAlmostEqual(
            dmg.getAttackOffenseArcheryFactor(dmg.AttackInfo(a, d, 0, True)), 0.50)

    def test_bless_factor(self):
        # L226-231: GENERAL_DAMAGE_PREMY / 100
        a = mk(0, 1, general_damage_premy=25)
        d = mk(0, 1, 1)
        self.assertAlmostEqual(
            dmg.getAttackBlessFactor(dmg.AttackInfo(a, d)), 0.25)

    def test_luck_deathblow_double(self):
        # L247-269
        a = mk(0, 1, bonus_damage_percentage=100)
        d = mk(0, 1, 1)
        self.assertEqual(dmg.getAttackLuckFactor(dmg.AttackInfo(a, d, lucky=True)), 1.0)
        self.assertEqual(dmg.getAttackLuckFactor(dmg.AttackInfo(a, d)), 0.0)
        self.assertEqual(dmg.getAttackDeathBlowFactor(dmg.AttackInfo(a, d, death_blow=True)), 1.0)
        self.assertEqual(dmg.getAttackDoubleDamageFactor(dmg.AttackInfo(a, d, double_damage=True)), 1.0)

    def test_jousting(self):
        # L271-277: chargeDistance * JOUSTING / 100; defender immunity blocks it
        ch = mk(11, 1)   # Champion jousting 5
        sw = mk(6, 1, 1) # Swordsman: no CHARGE_IMMUNITY
        self.assertAlmostEqual(
            dmg.getAttackJoustingFactor(dmg.AttackInfo(ch, sw, charge_distance=4)), 0.20)
        self.assertEqual(
            dmg.getAttackJoustingFactor(dmg.AttackInfo(ch, sw, charge_distance=0)), 0.0)
        hb = mk(1, 1, 1)  # Halberdier has CHARGE_IMMUNITY (castle.json)
        self.assertEqual(
            dmg.getAttackJoustingFactor(dmg.AttackInfo(ch, hb, charge_distance=4)), 0.0)

    def test_hate_creature(self):
        # L288-293: attacker's HATE[defender] / 100
        ti = mk(41, 1)   # Titan hates blackDragon 50
        bd = mk(83, 1, 1)
        self.assertAlmostEqual(dmg.getAttackHateCreatureFactor(dmg.AttackInfo(ti, bd)), 0.5)
        self.assertEqual(dmg.getAttackHateCreatureFactor(dmg.AttackInfo(bd, ti)), 0.5)
        pk = mk(0, 1, 1)
        self.assertEqual(dmg.getAttackHateCreatureFactor(dmg.AttackInfo(ti, pk)), 0.0)

    def test_hate_trait(self):
        # L295-306: HATES_TRAIT keyed on a bonus field the defender has
        a = mk(0, 1, hates_traits={"undead": 50})
        d = mk(0, 1, 1, undead=1)
        self.assertAlmostEqual(dmg.getAttackHateTraitFactor(dmg.AttackInfo(a, d)), 0.5)
        d2 = mk(0, 1, 1)
        self.assertEqual(dmg.getAttackHateTraitFactor(dmg.AttackInfo(a, d2)), 0.0)

    def test_revenge(self):
        # L308-320: sqrt((total+1)*hp/(cur+hp) - 1)
        a = mk(0, 10, revenge=True)     # hp 10, total 10, cur = 10*10 = 100
        # (10+1)*10/(100+10) - 1 = 110/110 - 1 = 0 → sqrt(0) = 0
        d = mk(0, 1, 1)
        self.assertAlmostEqual(dmg.getAttackRevengeFactor(dmg.AttackInfo(a, d)), 0.0)
        a.damage(50)                    # cur = 50; 110/60 - 1 = 0.8333 → sqrt
        self.assertAlmostEqual(dmg.getAttackRevengeFactor(dmg.AttackInfo(a, d)),
                               math.sqrt(110.0 / 60.0 - 1.0))

    def test_vulnerable_from_back(self):
        # L279-286 + CBattleInfoCallback.cpp isToReverse
        # attacker at 86 (x=1,y=5), defender at 87 (x=2,y=5): defender is to
        # the RIGHT of attacker = in front for ATTACKER side → not reversed.
        a = mk(0, 1)
        d = mk(0, 1, 1, vulnerable_from_back=50)
        a.position = 86
        d.position = 87
        self.assertEqual(dmg.getAttackFromBackFactor(dmg.AttackInfo(a, d)), 0.0)
        # defender at 85 (left of attacker) → behind attacker → reversed
        d.position = 85
        self.assertAlmostEqual(dmg.getAttackFromBackFactor(dmg.AttackInfo(a, d)), 0.5)


class TestDefenseFactors(unittest.TestCase):
    def test_armorer(self):
        # L339-345
        a = mk(0, 1)
        d = mk(0, 1, 1, general_damage_reduction_all=15)
        self.assertAlmostEqual(dmg.getDefenseArmorerFactor(dmg.AttackInfo(a, d)), 0.15)

    def test_shield_and_air_shield(self):
        # L347-360
        a = mk(0, 1)
        d = mk(0, 1, 1, general_damage_reduction_melee=30, general_damage_reduction_ranged=50)
        self.assertAlmostEqual(
            dmg.getDefenseMagicShieldFactor(dmg.AttackInfo(a, d, 0, False)), 0.30)
        self.assertAlmostEqual(
            dmg.getDefenseMagicShieldFactor(dmg.AttackInfo(a, d, 0, True)), 0.50)

    def test_range_penalty(self):
        # L362-378 + CBattleInfoCallback.cpp L2018-2047
        ar = mk(2, 10)   # Archer shooter
        pk = mk(0, 10, 1)
        ar.position = 86
        # dist 86->96 = 10 → NOT a penalty (<= 10)
        pk.position = 96
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ar, pk, 0, True)), 0.0)
        # dist 86->97 = 11 → penalty 0.5
        pk.position = 97
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ar, pk, 0, True)), 0.5)

    def test_no_distance_penalty(self):
        # Sharpshooter NO_DISTANCE_PENALTY → no penalty at any distance
        ss = mk(137, 10)
        pk = mk(0, 10, 1)
        ss.position = 86
        pk.position = 100
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ss, pk, 0, True)), 0.0)

    def test_melee_penalty(self):
        # L380-391: shooter in melee → 0.5 unless NO_MELEE_PENALTY
        ar = mk(2, 10)
        ze = mk(9, 10)     # Zealot NO_MELEE_PENALTY
        ti = mk(41, 10)    # Titan NO_MELEE_PENALTY
        pk = mk(0, 10, 1)
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ar, pk, 0, False)), 0.5)
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ze, pk, 0, False)), 0.0)
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(ti, pk, 0, False)), 0.0)
        # a non-shooter melee attacker has no penalty
        pk2 = mk(0, 10)
        self.assertEqual(dmg.getDefenseRangePenaltiesFactor(
            dmg.AttackInfo(pk2, pk, 0, False)), 0.0)

    def test_obstacle_factor_is_zero(self):
        # L394-406 — walls only in siege; field battle → 0
        a = mk(2, 10)
        d = mk(0, 10, 1)
        self.assertEqual(dmg.getDefenseObstacleFactor(dmg.AttackInfo(a, d, 0, True)), 0.0)

    def test_unlucky(self):
        # L408-413
        a = mk(0, 1)
        d = mk(0, 1, 1)
        self.assertEqual(dmg.getDefenseUnluckyFactor(dmg.AttackInfo(a, d, unlucky=True)), 0.5)
        self.assertEqual(dmg.getDefenseUnluckyFactor(dmg.AttackInfo(a, d)), 0.0)

    def test_blind_paralysis(self):
        # L415-419
        a = mk(0, 1, blind_paralysis=50)
        d = mk(0, 1, 1)
        self.assertAlmostEqual(
            dmg.getDefenseBlindParalysisFactor(dmg.AttackInfo(a, d)), 0.5)

    def test_forgetfulness(self):
        # L421-441: FORGETFULL val 0/1 → 0.5 (shooting only)
        ar = mk(2, 10, forgetful=0)
        pk = mk(0, 10, 1)
        self.assertEqual(dmg.getDefenseForgetfulnessFactor(
            dmg.AttackInfo(ar, pk, 0, True)), 0.5)
        self.assertEqual(dmg.getDefenseForgetfulnessFactor(
            dmg.AttackInfo(ar, pk, 0, False)), 0.0)
        ar.bonuses.forgetful = 2    # advanced+: no factor (VCMI warns)
        self.assertEqual(dmg.getDefenseForgetfulnessFactor(
            dmg.AttackInfo(ar, pk, 0, True)), 0.0)

    def test_petrification(self):
        # L443-450
        a = mk(0, 1)
        d = mk(0, 1, 1, general_damage_reduction_all_spell=50)
        self.assertAlmostEqual(
            dmg.getDefensePetrificationFactor(dmg.AttackInfo(a, d)), 0.5)

    def test_magic_and_mind_elemental(self):
        # L452-478
        me = mk(121, 10)   # Magic Elemental
        pe = mk(120, 10)   # Psychic Elemental
        bd = mk(83, 10, 1) # Black Dragon level_spell_immunity 5
        self.assertEqual(dmg.getDefenseMagicFactor(dmg.AttackInfo(me, bd)), 0.5)
        self.assertEqual(dmg.getDefenseMagicFactor(dmg.AttackInfo(me, mk(0, 10, 1))), 0.0)
        self.assertEqual(dmg.getDefenseMindFactor(dmg.AttackInfo(pe, bd)), 0.0)
        ti = mk(41, 10, 1)  # Titan mind_immunity True
        self.assertEqual(dmg.getDefenseMindFactor(dmg.AttackInfo(pe, ti)), 0.5)

    def test_damage_cap(self):
        # L544-554
        a = mk(13, 10)
        d = mk(0, 10, 1, damage_received_cap=25)
        self.assertEqual(dmg.getDamageCap(dmg.AttackInfo(a, d)), 10 * 25 // 100)  # 2
        d2 = mk(0, 10, 1)
        self.assertIsNone(dmg.getDamageCap(dmg.AttackInfo(a, d2)))


class TestFactorsAndCasualties(unittest.TestCase):
    def test_factor_list_sizes(self):
        # L480-512: 11 attack factors + 11 defense factors, fixed order
        a = mk(41, 20)
        d = mk(83, 20, 1)
        info = dmg.AttackInfo(a, d)
        self.assertEqual(len(dmg.getAttackFactors(info)), 11)
        self.assertEqual(len(dmg.getDefenseFactors(info)), 11)

    def test_casualties_boundaries(self):
        # L522-531: first_hp_left based
        pk = mk(0, 10)   # 10 HP each, 10 creatures
        self.assertEqual(dmg.getCasualties(9, pk), 0)
        self.assertEqual(dmg.getCasualties(10, pk), 1)
        self.assertEqual(dmg.getCasualties(19, pk), 1)
        self.assertEqual(dmg.getCasualties(20, pk), 2)
        self.assertEqual(dmg.getCasualties(25, pk), 2)
        self.assertEqual(dmg.getCasualties(1000, pk), 10)   # capped at count


class TestGoldenDamageRanges(unittest.TestCase):
    """Hand-worked calculateDmgRange values (L556-595)."""

    def test_archangel_vs_halberdier(self):
        # 10 Archangel: atk 30, dmg 50, base 500
        # 100 Halberdier: def 5 → adv 25 → 1 + 0.05*25 = 2.25
        # 500 * 2.25 = 1125 → kills: (1125-10)//10 + 1 = 112 → capped at 100
        aa = mk(13, 10)
        hb = mk(1, 100, 1)
        self.assertEqual(dmg.calculateDmgRange(dmg.AttackInfo(aa, hb, 0, False)),
                         (1125, 1125, 100, 100))

    def test_archer_vs_pikeman_no_penalty_and_penalty(self):
        # 10 Archer: atk 6, dmg 2-3 → base 20-30; Pikeman def 5 → adv 1 → 1.05
        # range <= 10: 21 .. 31.5 → floor 21, 31
        # range 14 > 10: ×0.5 → 10.5 → 10; 15.75 → 15
        ar = mk(2, 10)
        pk = mk(0, 40, 1)
        ar.position = 86
        pk.position = 96      # dist 10
        info = dmg.AttackInfo(ar, pk, 0, True)
        self.assertEqual(dmg.calculateDmgRange(info)[:2], (21, 31))
        pk.position = 100     # dist 14
        info = dmg.AttackInfo(ar, pk, 0, True)
        self.assertEqual(dmg.calculateDmgRange(info)[:2], (10, 15))

    def test_archer_melee_penalty(self):
        # same numbers, melee attack → 0.5 melee penalty → (10, 15)
        ar = mk(2, 10)
        pk = mk(0, 40, 1)
        ar.position = 86
        pk.position = 87
        info = dmg.AttackInfo(ar, pk, 0, False)
        self.assertEqual(dmg.calculateDmgRange(info)[:2], (10, 15))

    def test_titan_vs_black_dragon_melee_hate(self):
        # 20 Titan atk 24 dmg 40-60 (base 800-1200) vs 20 BD def 25
        # → defense adv 1 → R1 0.025 → def total 0.975
        # attack: 1 + hate 0.5 = 1.5 → 800*1.5*0.975 = 1170, 1200*1.5*0.975 = 1755
        ti = mk(41, 20)
        bd = mk(83, 20, 1)
        self.assertEqual(dmg.calculateDmgRange(dmg.AttackInfo(ti, bd, 0, False)),
                         (1170, 1755, 3, 5))

    def test_black_dragon_vs_titan_melee_hate(self):
        # 20 BD atk 25 dmg 40-50 (base 800-1000) vs Titan def 24 → adv 1 →
        # attack 1 + 0.05 (skill) + 0.5 (hate) = 1.55 → 1240, 1550
        bd = mk(83, 20, 1)
        ti = mk(41, 20)
        self.assertEqual(dmg.calculateDmgRange(dmg.AttackInfo(bd, ti, 0, False)),
                         (1240, 1550, 4, 5))

    def test_titan_shooting_at_long_range(self):
        # Titan shooting at dist 14: 0.5 distance penalty on 1170..1755
        ti = mk(41, 20)
        bd = mk(83, 20, 1)
        ti.position = 86
        bd.position = 100
        info = dmg.AttackInfo(ti, bd, 0, True)
        self.assertEqual(dmg.calculateDmgRange(info)[:2], (585, 877))

    def test_floating_point_floor_artifact(self):
        # Real VCMI float artifact (README limitation 6):
        # 10 Archangel (dmg 50, base 500) vs Halberdier-defence... here:
        # 100 Halberdier (dmg 2-3, base 200-300) attacking 10 Archangel
        # (def 30, atk 6 -> adv 24): 0.025*24 = 0.6000000000000001;
        # 1 - 0.6000000000000001 = 0.3999999999999999;
        # 200*0.3999999999999999 = 79.99999999999999 → floor 79 (not 80);
        # 300*... = 119.99999999999997 → floor 119.
        hb = mk(1, 100)
        aa = mk(13, 10, 1)
        self.assertEqual(dmg.calculateDmgRange(dmg.AttackInfo(hb, aa, 0, False))[:2],
                         (79, 119))
        # and the clean half case: def 24 vs atk 4 (adv 20) → 0.5 exactly
        a = mk(0, 1)
        d = mk(0, 1, 1, primary_defense=19)
        self.assertEqual(dmg.calculateDmgRange(dmg.AttackInfo(a, d))[:2], (1, 1))


class TestTotalAttacks(unittest.TestCase):
    def test_total_attacks_marksman(self):
        # CUnitState.cpp L715-720 + castle.json extraAttack ONLY_DISTANCE_FIGHT
        mm = mk(3, 10)
        self.assertEqual(mm.total_attacks(True), 2)
        self.assertEqual(mm.total_attacks(False), 1)

    def test_total_attacks_crusader(self):
        # castle.json crusader extraAttack has NO effectRange → NO_LIMIT →
        # BonusCache.cpp L180-181 applies to melee AND ranged selectors
        cr = mk(7, 10)
        self.assertEqual(cr.total_attacks(False), 2)
        self.assertEqual(cr.total_attacks(True), 2)

    def test_total_attacks_grand_elf_and_wolf_raider(self):
        # rampart.json grandElf doubleShot = ONLY_DISTANCE_FIGHT → ranged only
        self.assertEqual(mk(19, 10).total_attacks(True), 2)
        self.assertEqual(mk(19, 10).total_attacks(False), 1)
        # stronghold.json hobgoblinWolfRider extraAttack has NO effectRange →
        # NO_LIMIT → both selectors (BonusCache.cpp L177-196)
        self.assertEqual(mk(87, 10).total_attacks(False), 2)
        self.assertEqual(mk(87, 10).total_attacks(True), 2)


class TestCombatantHealth(unittest.TestCase):
    # CHealth CUnitState.cpp L160-300
    def test_count_and_first_hp(self):
        p = mk(0, 10)          # 10 HP each
        self.assertEqual(p.count, 10)
        self.assertEqual(p.first_hp_left, 10)
        p.damage(5)
        self.assertEqual(p.count, 10)
        self.assertEqual(p.first_hp_left, 5)
        p.damage(5)
        self.assertEqual(p.count, 9)
        self.assertEqual(p.first_hp_left, 10)

    def test_overkill_clip(self):
        p = mk(0, 2)
        applied = p.damage(1000)
        self.assertEqual(applied, 20)
        self.assertEqual(p.count, 0)
        self.assertFalse(p.alive())

    def test_retaliations(self):
        g = mk(4, 10)        # Griffin ADDITIONAL_RETALIATION → 2 per round
        rg = mk(5, 10)       # Royal Griffin UNLIMITED → unlimited
        pk = mk(0, 10)
        self.assertEqual(g.retaliations_total(), 2)
        self.assertIsNone(rg.retaliations_total())
        self.assertEqual(pk.retaliations_total(), 1)
        g.use_retaliation(); g.use_retaliation()
        self.assertFalse(g.able_to_retaliate())
        for _ in range(100):
            rg.use_retaliation()
        self.assertTrue(rg.able_to_retaliate())
        g.reset_round()
        self.assertTrue(g.able_to_retaliate())


if __name__ == "__main__":
    unittest.main()
