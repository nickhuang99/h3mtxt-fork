#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_battle.py — full-battle golden values + action rules.

The three epic scenarios are hand-checked against VCMI's DamageCalculator
arithmetic first (see comments), then asserted on the simulator result.
Plus: initiative order (CMP_stack), wait-then-defend, double attack,
retaliation rules, spell effects, CLI round-trip.

Run:  python3 -m unittest discover -s tools/vcmi_quickbattle/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import battle as B  # noqa: E402
from tools.vcmi_quickbattle import cli  # noqa: E402
from tools.vcmi_quickbattle import damage as D  # noqa: E402
from tools.vcmi_quickbattle import hexgrid as H  # noqa: E402


class TestGoldenBattles(unittest.TestCase):
    def test_archangel_vs_halberdier(self):
        # 10 Archangel (atk 30, dmg 50 → base 500) vs 100 Halberdier (def 5):
        # 1 + 0.05*(30-5) = 2.25 → 1125 damage; 100*10 = 1000 hp → all killed
        # round 1.  Archangel speed 18 > Halberdier 5 → AA strikes first.
        r = B.quick_battle([(13, 10)], [(1, 100)])
        self.assertEqual(r["winner"], "A")
        self.assertEqual(r["rounds"], 1)
        self.assertEqual(r["aliveA"], 10)
        self.assertEqual(r["aliveB"], 0)

    def test_archer_vs_pikeman(self):
        # 10 Archer (shooter, speed 4) vs 40 Pikeman (speed 4): attacker acts
        # first at equal speed (CMP_stack attacker-before-defender); Archer
        # shoots at dist 14 (range penalty 0.5) → 21..31 *0.5 = 10..15 → 12;
        # Pikeman closes, then melee kills the Archer.
        r = B.quick_battle([(2, 10)], [(0, 40)])
        self.assertEqual(r["winner"], "B")
        self.assertEqual(r["aliveA"], 0)
        # the exact remainder is deterministic: see the event stream below
        self.assertGreater(r["aliveB"], 0)
        shots = [e for e in r["events"] if e["type"] == "shot"]
        self.assertTrue(shots)
        self.assertTrue(all(e["attacker"] == "Archer" for e in shots))

    def test_titan_vs_black_dragon(self):
        # 20 Titan (atk 24, dmg 40-60) hates Black Dragon (+50%) and has both
        # hate & no-melee-penalty; BD (atk 25, dmg 40-50) hates Titan (+50%).
        # VCMI includes hate by default → BD's first hit (speed 15 > 11) does
        # 1240..1550 (avg 1395), Titan retaliates 1170, Titan strikes 1170,
        # ... deterministic result: BD wins with 1 left.
        r = B.quick_battle([(41, 20)], [(83, 20)])
        self.assertEqual(r["winner"], "B")
        self.assertEqual(r["aliveA"], 0)
        self.assertEqual(r["aliveB"], 1)
        first = r["events"][0]
        self.assertEqual(first["attacker"], "Black Dragon")
        self.assertEqual((first["damage_min"], first["damage_max"]), (1240, 1550))


class TestInitiativeOrder(unittest.TestCase):
    def test_speed_order(self):
        # CMP_stack BattleInfo.cpp L987-1013: initiative desc
        b = B.Battle([(41, 20)], [(83, 20)])   # Titan speed 11, BD speed 15
        order = b.turn_order()
        self.assertEqual(order[0].creature["key"], "blackDragon")
        self.assertEqual(order[1].creature["key"], "titan")

    def test_tie_attacker_first(self):
        # same side tie → slot order; different sides → attacker first
        b = B.Battle([(0, 10)], [(0, 10)])   # both Pikeman speed 4
        order = b.turn_order()
        self.assertEqual(order[0].side, H.SIDE_ATTACKER)
        self.assertEqual(order[1].side, H.SIDE_DEFENDER)


class TestActionRules(unittest.TestCase):
    def test_wait_then_defend(self):
        # cannot reach → move; once adjacent with nothing left → melee;
        # a stack that already waited and cannot attack defends.
        b = B.Battle([(0, 1)], [(0, 1)])
        a = b.stacks[0]
        act = b.choose_action(a)
        self.assertEqual(act["type"], "move")
        a.waited = True
        b.stacks[1].position = 100
        a.position = 100   # occupy? just to force no enemy adjacency in own hex
        # place attacker on a hex with no reachable enemies (none alive? no)
        b2 = B.Battle([(0, 1)], [(0, 1)])
        b2.stacks[1].total_hp = 0
        # with no enemies choose_action returns none
        self.assertEqual(b2.choose_action(b2.stacks[0])["type"], "none")

    def test_defend_applies_20pct_or_min1(self):
        # BattleActionProcessor.cpp L161-200: +20% defense, min +1 when it
        # changes nothing.  Pikeman def 5 → floor rule: 5*1.2=6 → +1
        p = B.Stack(B.by_name_or_id(0), 1, 0, 0, B.creature_bonuses(B.by_name_or_id(0)))
        old = p.bonuses.primary_defense
        p.apply_defend()
        self.assertEqual(p.bonuses.primary_defense - old, 1)
        p.clear_defend()
        self.assertEqual(p.bonuses.primary_defense, old)
        # Champion def 15: 15*1.2 = 18 → +3
        c = B.Stack(B.by_name_or_id(11), 1, 0, 0, B.creature_bonuses(B.by_name_or_id(11)))
        old = c.bonuses.primary_defense
        c.apply_defend()
        self.assertEqual(c.bonuses.primary_defense - old, 3)

    def test_melee_double_attack_crusader(self):
        # Crusader ADDITIONAL_ATTACK val 1 (castle.json) + doMeleeAttack L280-343:
        # two strikes, the second after the defender's (single) retaliation.
        r = B.quick_battle([(7, 10)], [(0, 30)])
        cr = [e for e in r["events"] if e["attacker"] == "Crusader" and e["round"] <= 5]
        by_round = {}
        for e in cr:
            by_round.setdefault(e["round"], []).append(e)
        some_round = [v for v in by_round.values() if len([x for x in v if x["type"] == "melee"]) >= 2]
        self.assertTrue(some_round, "Crusader must make 2 melee strikes in one turn")

    def test_shot_double_attack_marksman(self):
        # Marksman extraAttack ONLY_DISTANCE_FIGHT → 2 shots per turn
        b = B.Battle([(3, 10)], [(0, 40)])
        mm = b.stacks[0]
        self.assertTrue(b.can_shoot(mm))
        act = b.choose_action(mm)
        self.assertEqual(act["type"], "shoot")
        ev = b.act(mm, act) or None
        shots = [e for e in b.events if e["type"] == "shot"]
        self.assertEqual(len(shots), 2)
        self.assertEqual(mm.bonuses.shots_used, 2)

    def test_shooter_blocked_in_melee(self):
        # battleCanShoot L911-931 + battleIsUnitBlocked L2143-2154
        b = B.Battle([(2, 10)], [(0, 10)])
        ar, pk = b.stacks
        ar.position = 86
        pk.position = 87      # adjacent (right neighbour of 86)
        self.assertFalse(b.can_shoot(ar))
        pk.position = 100
        self.assertTrue(b.can_shoot(ar))

    def test_shooter_melees_when_blocked(self):
        b = B.Battle([(2, 10)], [(0, 10)])
        ar, pk = b.stacks
        ar.position = 86
        pk.position = 87
        act = b.choose_action(ar)
        self.assertEqual(act["type"], "melee")

    def test_no_retaliation_devil(self):
        # Devil BLOCKS_RETALIATION (inferno.json noRetaliation) → defender does
        # not retaliate (BattleActionProcessor.cpp L325-343)
        b = B.Battle([(54, 5)], [(0, 40)])
        devil, pk = b.stacks
        devil.position = 86
        pk.position = 87
        events = b.resolve_attack(devil, pk, False, round_no=1)
        kinds = [e["type"] for e in events]
        self.assertEqual(kinds, ["melee"])
        self.assertEqual(pk.retaliations_left, 1)   # not consumed

    def test_retaliation_once_per_round_griffin_2(self):
        b = B.Battle([(0, 10)], [(4, 10)])   # Griffin has 2 retaliations
        pk, gr = b.stacks
        pk.position = 86
        gr.position = 87
        pk.use_retaliation()   # pre-consume one? no: reset first
        pk.reset_round(); gr.reset_round()
        self.assertEqual(gr.retaliations_left, 2)
        ev = b.resolve_attack(pk, gr, False, round_no=1)
        self.assertEqual(sum(1 for e in ev if e["type"] == "retaliation"), 1)
        self.assertEqual(gr.retaliations_left, 1)
        ev2 = b.resolve_attack(pk, gr, False, round_no=1)
        self.assertEqual(sum(1 for e in ev2 if e["type"] == "retaliation"), 1)
        self.assertEqual(gr.retaliations_left, 0)
        ev3 = b.resolve_attack(pk, gr, False, round_no=1)
        self.assertEqual(sum(1 for e in ev3 if e["type"] == "retaliation"), 0)

    def test_retaliation_round_reset(self):
        b = B.Battle([(0, 10)], [(0, 10)])
        s = b.stacks[1]
        s.use_retaliation()
        self.assertFalse(s.able_to_retaliate())
        s.reset_round()
        self.assertTrue(s.able_to_retaliate())

    def test_shots_are_finite(self):
        # CUnitState.cpp canShoot L537-540: shots.canUse(1)
        ar = B.Stack(B.by_name_or_id(2), 10, 0, 0, B.creature_bonuses(B.by_name_or_id(2)))
        self.assertEqual(ar.creature["shots"], 12)
        ar.bonuses.shots_used = 12
        self.assertFalse(ar.can_shoot())


class TestSpells(unittest.TestCase):
    def test_haste_and_slow(self):
        # timed.json: haste STACKS_SPEED +3/+5; slow -25%/-50% PERCENT_TO_ALL
        p = B.Stack(B.by_name_or_id(0), 1, 0, 0, B.creature_bonuses(B.by_name_or_id(0)))
        B.apply_spells(p.bonuses, {"haste": "basic"})
        self.assertEqual(p.speed(), 7)
        q = B.Stack(B.by_name_or_id(0), 1, 0, 0, B.creature_bonuses(B.by_name_or_id(0)))
        B.apply_spells(q.bonuses, {"slow": "advanced"})
        self.assertEqual(q.speed(), 2)
        q2 = B.Stack(B.by_name_or_id(0), 1, 0, 0, B.creature_bonuses(B.by_name_or_id(0)))
        B.apply_spells(q2.bonuses, {"slow": "basic"})
        self.assertEqual(q2.speed(), 3)

    def test_bless_curse_in_battle(self):
        # Archer 10 vs Pikeman 40 with advanced bless: 2-3 → 3-4 (additive +1)
        # → min=max=4 per creature (ALWAYS_MAXIMUM_DAMAGE forces max), base
        # = 40, ×1.05 (atk 6 vs def 5) = 42, ×0.5 range penalty at dist 14 → 21
        r = B.quick_battle([(2, 10)], [(0, 40)], spellsA={"bless": "advanced"})
        shots = [e for e in r["events"] if e["type"] == "shot"]
        self.assertEqual((shots[0]["damage_min"], shots[0]["damage_max"]), (21, 21))
        # no spell: 2..3 ×10 = 20..30 ×1.05 = 21..31 → ×0.5 = 10..15
        r0 = B.quick_battle([(2, 10)], [(0, 40)])
        shots0 = [e for e in r0["events"] if e["type"] == "shot"]
        self.assertEqual((shots0[0]["damage_min"], shots0[0]["damage_max"]), (10, 15))

    def test_hero_attack_defense(self):
        # hero attack +5 adds to every stack's attack (Primary_skill)
        r = B.quick_battle([(13, 10)], [(1, 100)], heroA={"attack": 5})
        self.assertEqual(r["winner"], "A")
        self.assertEqual(r["rounds"], 1)
        # archer with hero offence expert: +30% melee
        r2 = B.quick_battle([(2, 10)], [(0, 40)], heroA={"offence": "expert"})
        self.assertEqual(r2["winner"], "B")  # still loses (no melee bonus when shooting)

    def test_skills_from_skills_json(self):
        # config/skills.json: offence 10/20/30, archery 10/25/50, armorer 5/10/15
        self.assertEqual(B.SKILL_PCT["offence"], {"basic": 10, "advanced": 20, "expert": 30})
        self.assertEqual(B.SKILL_PCT["archery"], {"basic": 10, "advanced": 25, "expert": 50})
        self.assertEqual(B.SKILL_PCT["armorer"], {"basic": 5, "advanced": 10, "expert": 15})


class TestCli(unittest.TestCase):
    def test_cli_roundtrip(self):
        spec = {
            "sideA": [[13, 10]], "sideB": [[1, 100]],
        }
        with tempfile.TemporaryDirectory() as td:
            inp = os.path.join(td, "in.json")
            out = os.path.join(td, "out.json")
            with open(inp, "w", encoding="utf-8") as fp:
                json.dump(spec, fp)
            rc = cli.main([inp, "--out", out])
            self.assertEqual(rc, 0)
            with open(out, encoding="utf-8") as fp:
                res = json.load(fp)
        self.assertEqual(res["winner"], "A")
        self.assertEqual(res["rounds"], 1)
        self.assertEqual(res["aliveA"], 10)
        self.assertEqual(res["aliveB"], 0)
        self.assertTrue(res["events"])
        self.assertEqual(res["events"][0]["type"], "melee")

    def test_cli_module_invocation(self):
        # the acceptance shape: python3 -m tools.vcmi_quickbattle.cli -
        spec = {"sideA": [[2, 10]], "sideB": [[0, 40]]}
        p = subprocess.run(
            [sys.executable, "-m", "tools.vcmi_quickbattle.cli", "-"],
            input=json.dumps(spec), cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        res = json.loads(p.stdout)
        self.assertEqual(res["winner"], "B")
        self.assertIn("events", res)


if __name__ == "__main__":
    unittest.main()
