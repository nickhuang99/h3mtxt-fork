#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_aisim.py — unit tests for aisim.py / compare_feedback.py.

Run:  python3 tools/battlesim/tests/test_aisim.py
"""
import csv
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BS = os.path.dirname(HERE)
sys.path.insert(0, BS)
import aisim  # noqa: E402
import day1sim  # noqa: E402
import compare_feedback  # noqa: E402


def tiny_ai_map(behavior=0, can_human=0, diff=4, two_heroes=False):
    """A 14x14 map: player 'red' AI (behavior), player 'blue' human.

    Blue has a hero with a strong army; red has a hero and a monster next to it.
    """
    W = 14
    tiles = []
    for y in range(W):
        for x in range(W):
            tiles.append({"terrain_type": 2, "terrain_sprite": 0, "river_type": 0,
                          "river_sprite": 0, "road_type": 0, "road_sprite": 0,
                          "flags": {}})
    tm = [
        {"def": "flat.def", "passability": [0] * 6, "actionability": [0] * 6,
         "object_class": 0, "object_subclass": 0, "is_ground": 0},
        {"def": "hero.def", "passability": [0] * 6, "actionability": [0] * 6,
         "object_class": 34, "object_subclass": 0, "is_ground": 0},
        {"def": "mon.def", "passability": [0] * 6, "actionability": [128] + [0] * 5,
         "object_class": 54, "object_subclass": 0, "is_ground": 0},
        {"def": "res.def", "passability": [0] * 6, "actionability": [128] + [0] * 5,
         "object_class": 79, "object_subclass": 6, "is_ground": 0},
        {"def": "town.def", "passability": [0] * 6, "actionability": [32] + [0] * 5,
         "object_class": 98, "object_subclass": 0, "is_ground": 0},
    ]
    objs = [
        {"coordinates": {"x": 3, "y": 3, "z": 0}, "template_idx": 1,
         "properties": {"owner": 0, "type": 0, "name": "Orrin",
                        "experience": 0, "creatures": [
                            {"type": 13, "quantity": 5}]}},
        {"coordinates": {"x": 4, "y": 3, "z": 0}, "template_idx": 2,
         "properties": {"absod_id": 1, "quantity": 5, "disposition": 2}},
        {"coordinates": {"x": 5, "y": 3, "z": 0}, "template_idx": 3,
         "properties": {"quantity": 5}},
        {"coordinates": {"x": 2, "y": 2, "z": 0}, "template_idx": 4,
         "properties": {"owner": 0, "name": "Castle"}},
        {"coordinates": {"x": 10, "y": 10, "z": 0}, "template_idx": 1,
         "properties": {"owner": 1, "type": 12, "name": "Ingham",
                        "experience": 0, "creatures": [
                            {"type": 0, "quantity": 2}]}},
        {"coordinates": {"x": 11, "y": 10, "z": 0}, "template_idx": 4,
         "properties": {"owner": 1, "name": "Castle2"}},
    ]
    if two_heroes:
        objs.append(
            {"coordinates": {"x": 6, "y": 3, "z": 0}, "template_idx": 1,
             "properties": {"owner": 0, "type": 14, "name": "CentaurHero",
                            "experience": 0, "creatures": [
                                {"type": 13, "quantity": 3}]}})
    return {
        "format": 28,
        "basic_info": {"is_playable": 1, "map_size": W, "has_two_levels": 0,
                       "name": "tiny-ai", "description": "",
                       "difficulty": diff, "max_hero_level": 0},
        "players": {
            "red": {"can_be_human": can_human, "can_be_computer": 1,
                    "behavior": behavior,
                    "starting_hero": {"type": 0, "portrait": 255, "name": "Orrin"},
                    "main_town": {"coordinates": {"x": 2, "y": 2, "z": 0},
                                  "town_type": 0},
                    "heroes": [{"type": 0, "name": ""},
                               {"type": 14, "name": ""}]},
            "blue": {"can_be_human": 1, "can_be_computer": 0,
                     "behavior": 0,
                     "starting_hero": {"type": 12, "portrait": 255,
                                       "name": "Ingham"},
                     "main_town": {"coordinates": {"x": 11, "y": 10, "z": 0},
                                   "town_type": 0},
                     "heroes": [{"type": 12, "name": ""}]},
        },
        "additional_info": {"victory_condition": {"type": 255},
                            "loss_condition": {"type": 0}},
        "tiles": tiles,
        "objects_templates": tm,
        "objects": objs,
        "timed_events": [],
        "padding": [],
    }


def _mi(j):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                     encoding="utf-8") as fp:
        json.dump(j, fp)
        p = fp.name
    try:
        return day1sim.load_map(p)
    finally:
        os.unlink(p)


class TestAisim(unittest.TestCase):
    def test_describe_roles_and_difficulty_table(self):
        txt = aisim.describe_roles()
        for r in ("builder", "explorer", "fighter"):
            self.assertIn(r, txt)
        # wiki table values
        self.assertEqual(aisim.DIFFICULTY[1]["max_ai_heroes"], 3)
        self.assertEqual(aisim.DIFFICULTY[2]["max_ai_heroes"], 4)
        self.assertEqual(aisim.DIFFICULTY[3]["max_ai_heroes"], 5)
        self.assertEqual(aisim.DIFFICULTY[4]["max_ai_heroes"], 6)
        self.assertEqual(aisim.DIFFICULTY[4]["world_hero_cap"], 21)
        self.assertEqual(aisim.DIFFICULTY[4]["human_gold"], 0)

    def test_role_from_behavior_field(self):
        self.assertEqual(aisim.BEHAVIOR_TO_ROLE[1], "fighter")
        self.assertEqual(aisim.BEHAVIOR_TO_ROLE[2], "builder")
        self.assertEqual(aisim.BEHAVIOR_TO_ROLE[3], "explorer")
        self.assertIsNone(aisim.BEHAVIOR_TO_ROLE[0])
        pl = {"can_be_human": 0, "can_be_computer": 1, "behavior": 2}
        self.assertEqual(aisim._player_role("red", pl, "s"), "builder")
        # Random behavior is deterministic for the same seed+color
        pl0 = {"can_be_human": 0, "can_be_computer": 1, "behavior": 0}
        a = aisim._player_role("red", pl0, "s")
        b = aisim._player_role("red", pl0, "s")
        self.assertEqual(a, b)
        self.assertIn(a, aisim.ROLES)

    def test_simulate_deterministic_and_verdict_keys(self):
        mi = _mi(tiny_ai_map(behavior=1, can_human=0, diff=4))
        r1 = aisim.simulate_map(mi, days=3, seed="fixed")
        r2 = aisim.simulate_map(mi, days=3, seed="fixed")
        self.assertEqual(r1["verdict"], r2["verdict"])
        self.assertEqual(len(r1["players"]["red"]["daily"]), 3)
        for c, p in r1["players"].items():
            self.assertIn(p["verdict"],
                          ("dead_end", "likely_human_loss", "balanced_unknown"))
            self.assertEqual(p["difficulty"], "Impossible")
            self.assertIn("battle_log", p)
            self.assertTrue(p["is_human"] == (c == "blue"))

    def test_ai_hero_cap_respected_on_impossible(self):
        mi = _mi(tiny_ai_map(behavior=3, can_human=0, diff=4))
        r = aisim.simulate_map(mi, days=6, seed="cap")
        red = r["players"]["red"]
        # max_ai_heroes=6 for Impossible (wiki); never more than 6 hired+start
        self.assertLessEqual(red["heroes_final"], 6)
        self.assertLessEqual(len([h for h in red["daily"]]), 6)

    def test_human_start_gold_zero_on_impossible(self):
        mi = _mi(tiny_ai_map(behavior=1, can_human=0, diff=4))
        r = aisim.simulate_map(mi, days=1, seed="g")
        # blue (human) starts with 0 gold on Impossible + day-1 income 1000,
        # plus any resource/mine pickup on day 1 (<= 2000 more in this tiny map)
        self.assertEqual(aisim.START_GOLD_HUMAN[4], 0)
        g = r["players"]["blue"]["daily"][0]["gold"]
        self.assertGreaterEqual(g, 1000)
        self.assertLessEqual(g, 3000)

    def test_dead_end_verdict_when_hero_wiped(self):
        # Red's hero (5 angels? no — build a map where red loses: 1 pikeman vs
        # 5 archangels guard, weak troop 1 creature) -> hero dies -> dead_end.
        j = tiny_ai_map(behavior=1, can_human=0, diff=4)
        j["objects"][0]["properties"]["creatures"] = [{"type": 0, "quantity": 1}]
        j["objects"][1]["properties"]["quantity"] = 50  # strong enemy
        mi = _mi(j)
        r = aisim.simulate_map(mi, days=2, seed="dead")
        # Either red keeps fighting and dies, or skips (fight_ratio); if it
        # engaged and lost, dead_end must show.
        red = r["players"]["red"]
        if red["hero_losses"] > 0:
            self.assertEqual(red["verdict"], "dead_end")
        else:
            # no engagement => not dead_end; still a valid verdict
            self.assertIn(red["verdict"],
                          ("balanced_unknown", "likely_human_loss"))

    def test_verdict_priority_map(self):
        st = {
            "red": {"is_human": False, "final_strength": 10.0, "battles": 1,
                    "heroes": [{"alive": False, "troops": []}]},
            "blue": {"is_human": True, "final_strength": 50.0, "battles": 0,
                     "heroes": [{"alive": True, "troops": [(0, 5)]}]},
        }
        v = aisim._verdicts(st, None, 4)
        self.assertEqual(v["players"]["red"], "dead_end")
        self.assertEqual(v["map"], "dead_end")

    def test_compare_feedback_agree_disagree_missing(self):
        with tempfile.TemporaryDirectory() as d:
            tsv = os.path.join(d, "v.tsv")
            with open(tsv, "w", encoding="utf-8") as fp:
                fp.write("out\tverdict\nm1_xlmod.h3m\tlikely_human_loss\n"
                         "m2_xlmod.h3m\tbalanced_unknown\n")
            fb = os.path.join(d, "fb.csv")
            with open(fb, "w", encoding="utf-8") as fp:
                fp.write("map,human_verdict,player_color,notes\n"
                         "m1_xlmod.h3m,likely_human_loss,blue,ok\n"
                         "m2_xlmod.h3m,dead_end,blue,hard\n"
                         "m3_xlmod.h3m,balanced_unknown,blue,new\n")
            res = compare_feedback.compare(
                compare_feedback.load_tsv(tsv),
                compare_feedback.load_feedback(fb))
            s = res["summary"]
            self.assertEqual(s["total"], 3)
            self.assertEqual(s["agree"], 1)
            self.assertEqual(s["disagree"], 1)
            self.assertEqual(s["missing"], 1)
            txt = compare_feedback.format_table(res)
            self.assertIn("disagree", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
