#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_battlesim.py — hand-calculated acceptance tests for battlesim.py.

Run:  python3 tools/battlesim/tests/test_battlesim.py
        (or: python3 -m unittest discover -s tools/battlesim/tests -p 'test_*.py')

The three cases pinned by the epic acceptance criteria:
  1. 10 Archangel vs 100 Halberdier  -> 1 round, A all alive, B wiped
  2. 10 Archer vs 40 Pikeman         -> B wins, B left 30
  3. 20 Titan vs 20 Black Dragon     -> 10 rounds, A left 1 (hate off)
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import battlesim  # noqa: E402


class TestDamageFormula(unittest.TestCase):
    def setUp(self):
        self.t = battlesim.table()

    def test_attack_defense_caps(self):
        # wiki Damage: I1 = 0.05*(A-D), cap 4.0; R1 = 0.025*(D-A), cap 0.70
        def view(attack, defense, name="x", hates=None):
            c = {"attack": attack, "defense": defense, "name": name,
                 "hates": hates or []}
            return battlesim._View(c)
        hi = view(200, 0, "hi")
        lo = view(0, 0, "lo")
        self.assertEqual(battlesim.attack_factor(hi, lo), 1.0 + 4.0)
        self.assertEqual(battlesim.attack_factor(lo, hi), 1.0)
        wall = view(0, 200, "wall")          # defender with huge defense
        self.assertEqual(battlesim.defense_factor(lo, wall), 1.0 - 0.70)
        mid = view(12, 0, "mid")
        dfn = view(0, 2, "dfn")
        self.assertAlmostEqual(battlesim.attack_factor(mid, dfn), 1.0 + 0.05 * 10)

    def test_per_creature_damage(self):
        c = self.t.get(0)  # Pikeman dmg 1-3
        self.assertAlmostEqual(battlesim.per_creature_damage(c), 2.0)
        self.assertEqual(battlesim.per_creature_damage(c, bless="basic"), 3.0)
        self.assertEqual(battlesim.per_creature_damage(c, bless="advanced"), 4.0)
        self.assertEqual(battlesim.per_creature_damage(c, curse="basic"), 1.0)
        # advanced curse: floor(1*0.8)-1 = -1 -> floored to 1 (wiki Curse)
        self.assertEqual(battlesim.per_creature_damage(c, curse="advanced"), 1.0)
        c2 = self.t.get(41)  # Titan dmg 40-60
        self.assertEqual(battlesim.per_creature_damage(c2, curse="basic"), 40.0)
        self.assertEqual(battlesim.per_creature_damage(c2, curse="advanced"), 31.0)

    def test_speed_spells(self):
        st = battlesim.Stack(0, 10, "A")   # Pikeman speed 4
        self.assertEqual(st.speed(), 4)
        st.haste = "basic"
        self.assertEqual(st.speed(), 7)    # wiki Haste basic +3
        st.haste = "advanced"
        self.assertEqual(st.speed(), 9)    # wiki Haste advanced +5
        st.haste = None
        st.slow = "basic"
        self.assertEqual(st.speed(), 3)    # wiki Slow 75% of 4 -> 3
        st.slow = "expert"
        self.assertEqual(st.speed(), 2)    # wiki Slow 50% of 4 -> 2

    def test_range_and_melee_penalty(self):
        archer = battlesim.Stack(2, 10, "A")   # Archer: ranged, melee penalty
        target = battlesim.Stack(0, 40, "B")
        d_near, shot1 = battlesim.damage_of(archer, target, 5)
        d_far, shot2 = battlesim.damage_of(archer, target, 12)
        self.assertTrue(shot1 and shot2)
        self.assertAlmostEqual(d_far, d_near * 0.5)   # >10 hexes -> half (wiki Range_penalty)
        archer.shots = 0
        d_melee, shot3 = battlesim.damage_of(archer, target, 0)
        self.assertFalse(shot3)
        self.assertAlmostEqual(d_melee, d_near * 0.5)  # melee penalty (wiki Melee_penalty)

    def test_no_melee_penalty_creatures(self):
        titan = battlesim.Stack(41, 10, "A")   # Titan: no melee penalty
        target = battlesim.Stack(0, 40, "B")
        titan.shots = 0
        d_melee, is_shot = battlesim.damage_of(titan, target, 0)
        self.assertFalse(is_shot)
        # 10*50 avg * (1+0.05*(24-5)) = 500*1.95 = 975 (no 0.5 penalty)
        self.assertAlmostEqual(d_melee, 975.0)

    def test_double_attack_shooter_vs_melee(self):
        # Marksman shoots twice per round (two strikes, wiki Double_attack),
        # but melees ONCE and with the 0.5 melee penalty (wiki Melee_penalty).
        marksman = battlesim.Stack(3, 10, "A")  # Marksman: double attack, ranged
        target = battlesim.Stack(0, 100, "B")
        base = 10 * 2.5 * (1 + 0.05 * (6 - 5))    # one strike, no penalties
        r = battlesim.quick_battle([(3, 10)], [(0, 100)], dist=5, rounds=1)
        # total damage dealt in round 1 = 2 * base (two strikes back to back)
        self.assertAlmostEqual(1000 - r["stacksB"][0]["hp"], base * 2.0, places=1)
        # melee: single strike with 0.5 melee penalty
        marksman.shots = 0
        melee, _ = battlesim.damage_of(marksman, target, 0)
        self.assertAlmostEqual(melee, base * 0.5)

    def test_griffin_retaliations(self):
        self.assertEqual(self.t.get(4)["retaliations"], 2)    # Griffin
        self.assertIsNone(self.t.get(5)["retaliations"])      # Royal Griffin unlimited
        g = battlesim.Stack(4, 10, "A")
        g.reset_round()
        self.assertEqual(g.retaliations, 2)
        g.use_retaliation(); g.use_retaliation()
        self.assertFalse(g.can_retaliate())
        rg = battlesim.Stack(5, 10, "A")
        for _ in range(5):
            rg.use_retaliation()
        self.assertTrue(rg.can_retaliate())   # unlimited

    def test_no_enemy_retaliation_flag(self):
        naga = self.t.get(38)
        self.assertTrue(naga["attacker_no_retaliation"])
        pike = self.t.get(0)
        self.assertFalse(pike["attacker_no_retaliation"])


class TestHandCalcCases(unittest.TestCase):
    def test_case1_archangel_vs_halberdier(self):
        # 10 Archangel (A30 D30 dmg50 hp250) vs 100 Halberdier (A6 D5 dmg2-3 hp10)
        # base = 10*50 = 500; ADD = 30-5 = 25 -> 1 + 1.25 = 2.25; 500*2.25 = 1125
        # Halberdier total hp = 100*10 = 1000 -> all die in round 1
        r = battlesim.quick_battle([(13, 10)], [(1, 100)])
        self.assertEqual(r["winner"], "A")
        self.assertEqual(r["rounds"], 1)
        self.assertEqual(r["aliveA"], 10)
        self.assertEqual(r["aliveB"], 0)

    def test_case2_archer_vs_pikeman(self):
        r = battlesim.quick_battle([(2, 10)], [(0, 40)])
        self.assertEqual(r["winner"], "B")
        self.assertEqual(r["aliveA"], 0)
        self.assertEqual(r["aliveB"], 30)

    def test_case3_titan_vs_black_dragon(self):
        r = battlesim.quick_battle([(41, 20)], [(83, 20)])
        self.assertEqual(r["winner"], "A")
        self.assertEqual(r["rounds"], 10)
        self.assertEqual(r["aliveA"], 1)
        self.assertEqual(r["aliveB"], 0)

    def test_hate_flag_changes_titan_vs_dragon(self):
        # with the wiki I5 hate (+0.5) the Titan vs Black Dragon outcome moves
        r = battlesim.quick_battle([(41, 20)], [(83, 20)], use_hate=True)
        self.assertEqual(r["winner"], "B")
        self.assertEqual(r["aliveA"], 0)

    def test_hero_attack_defense_bonus(self):
        # hero attack/defense shift the ADD in the damage formula
        r0 = battlesim.quick_battle([(2, 10)], [(0, 40)])
        r1 = battlesim.quick_battle([(2, 10)], [(0, 40)],
                                    heroA={"attack": 5, "defense": 5})
        self.assertNotEqual(r0["aliveB"], r1["aliveB"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
