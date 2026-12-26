#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_day1sim.py — tests for day1sim.py on synthetic maps and the real demo JSONs.

Run:  python3 tools/battlesim/tests/test_day1sim.py
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BS = os.path.dirname(HERE)
sys.path.insert(0, BS)
import day1sim  # noqa: E402
import battlesim  # noqa: E402


def tiny_map():
    """A 12x12 single-level map with a hero, a monster, a resource and a town."""
    W = 12
    tiles = []
    for y in range(W):
        for x in range(W):
            tiles.append({"terrain_type": 2, "terrain_sprite": 0, "river_type": 0,
                          "river_sprite": 0, "road_type": 0, "road_sprite": 0,
                          "flags": {}})
    tm = [
        # 0: flat object (occupies only its own tile)
        {"def": "flat.def", "passability": [0, 0, 0, 0, 0, 0],
         "actionability": [0, 0, 0, 0, 0, 0], "object_class": 0,
         "object_subclass": 0, "is_ground": 0},
        # 1: hero (single reachable tile)
        {"def": "hero.def", "passability": [0, 0, 0, 0, 0, 0],
         "actionability": [0, 0, 0, 0, 0, 0], "object_class": 34,
         "object_subclass": 0, "is_ground": 0},
        # 2: monster
        {"def": "mon.def", "passability": [0, 0, 0, 0, 0, 0],
         "actionability": [128, 0, 0, 0, 0, 0], "object_class": 54,
         "object_subclass": 0, "is_ground": 0},
        # 3: resource
        {"def": "res.def", "passability": [0, 0, 0, 0, 0, 0],
         "actionability": [128, 0, 0, 0, 0, 0], "object_class": 79,
         "object_subclass": 6, "is_ground": 0},  # gold
        # 4: town
        {"def": "town.def", "passability": [0, 0, 0, 0, 0, 0],
         "actionability": [32, 0, 0, 0, 0, 0], "object_class": 98,
         "object_subclass": 0, "is_ground": 0},
    ]
    objs = [
        # hero at (2,2), owner red(0), type 0 (Orrin, Knight)
        {"coordinates": {"x": 2, "y": 2, "z": 0}, "template_idx": 1,
         "properties": {"owner": 0, "type": 0, "name": "Orrin", "experience": 0}},
        # monster at (4,2), type 0 (Pikeman), qty 5
        {"coordinates": {"x": 4, "y": 2, "z": 0}, "template_idx": 2,
         "properties": {"absod_id": 1, "quantity": 5, "disposition": 2}},
        # resource at (3,2): gold quantity 5 (stored in hundreds -> 500 gold)
        {"coordinates": {"x": 3, "y": 2, "z": 0}, "template_idx": 3,
         "properties": {"quantity": 5}},
        # town at (1,2), owner red
        {"coordinates": {"x": 1, "y": 2, "z": 0}, "template_idx": 4,
         "properties": {"owner": 0, "name": "Castle", "has_fort": 1}},
    ]
    return {
        "format": 28,
        "basic_info": {"is_playable": 1, "map_size": W, "has_two_levels": 0,
                       "name": "tiny", "description": "", "difficulty": 1,
                       "max_hero_level": 0},
        "players": {
            "red": {"can_be_human": 1, "can_be_computer": 1,
                    "starting_hero": {"type": 0, "portrait": 255, "name": "Orrin"},
                    "heroes": []},
        },
        "additional_info": {},
        "tiles": tiles,
        "objects_templates": tm,
        "objects": objs,
        "timed_events": [],
        "padding": [],
    }


class TestDay1Sim(unittest.TestCase):
    def test_strip_comments(self):
        txt = '{\n "a": 1, // comment\n "b": "x // not a comment",\n "c": [1, // c\n 2]\n}'
        j = json.loads(day1sim.strip_json_comments(txt))
        self.assertEqual(j["a"], 1)
        self.assertEqual(j["b"], "x // not a comment")
        self.assertEqual(j["c"], [1, 2])

    def test_tiny_map(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as fp:
            json.dump(tiny_map(), fp)
            path = fp.name
        try:
            mi = day1sim.load_map(path)
            res = day1sim.sim_map(mi)
        finally:
            os.unlink(path)
        self.assertIn("red", res["players"])
        p = res["players"]["red"]
        self.assertEqual(len(p["heroes"]), 1)
        h = p["heroes"][0]
        self.assertEqual(h["name"], "Orrin")
        self.assertEqual(h["attack"], 2)
        self.assertEqual(h["defense"], 2)
        # wiki default starting troops for Orrin
        self.assertTrue(h["troops"])
        # the gold resource (at 3,2) and monster (4,2) are within day-1 reach
        self.assertTrue(any(r["kind"] == "resource" and r["resource"] == "gold"
                            and r["quantity"] == 500 for r in p["resources"]))
        # town included
        self.assertTrue(any(t["kind"] == "town" for t in p["towns"]))
        # monster battle evaluated (5 Pikemen vs Orrin's default army)
        self.assertEqual(len(p["battles"]), 1)
        self.assertEqual(p["battles"][0]["creature"], 0)
        self.assertEqual(p["battles"][0]["quantity"], 5)
        self.assertIn(p["battles"][0]["battle"]["winner"], ("A", "B", "mutual"))

    def test_demo_outputs_exist(self):
        demo = os.path.join(BS, "demo")
        for name in ("The_Unnamed", "Unnamed_dispute", "Illuminati", "Ocean_Lands"):
            p = os.path.join(demo, name + ".day1.json")
            self.assertTrue(os.path.exists(p), p)
            with open(p, encoding="utf-8") as fp:
                j = json.load(fp)
            self.assertIn("players", j)
            for color, pl in j["players"].items():
                self.assertIn("battles", pl)
                self.assertIn("reachable", pl)
                self.assertIn("heroes", pl)

    def test_hand_calc_cases_via_module(self):
        r = battlesim.quick_battle([(13, 10)], [(1, 100)])
        self.assertEqual((r["winner"], r["rounds"], r["aliveA"], r["aliveB"]),
                         ("A", 1, 10, 0))
        r = battlesim.quick_battle([(2, 10)], [(0, 40)])
        self.assertEqual((r["winner"], r["aliveA"], r["aliveB"]), ("B", 0, 30))
        r = battlesim.quick_battle([(41, 20)], [(83, 20)])
        self.assertEqual((r["winner"], r["rounds"], r["aliveA"], r["aliveB"]),
                         ("A", 10, 1, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
