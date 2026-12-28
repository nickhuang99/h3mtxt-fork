#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for scenario_matrix.py (pure stdlib, no VCMI binary needed)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import scenario_matrix as sm  # noqa: E402


class ScenarioMatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.creatures = sm.load_creatures()
        cls.matrix = sm.build_matrix(target=220)

    def test_at_least_200_scenarios(self):
        self.assertGreaterEqual(len(self.matrix), 200)

    def test_unique_ids(self):
        ids = [c["id"] for c in self.matrix]
        self.assertEqual(len(ids), len(set(ids)))

    def test_all_creature_ids_exist(self):
        for c in self.matrix:
            for side in ("sideA", "sideB"):
                self.assertTrue(c[side], c["id"])
                self.assertLessEqual(len(c[side]), 7, c["id"])
                for cid, qty in c[side]:
                    self.assertIn(str(cid), self.creatures, c["id"])
                    self.assertGreater(qty, 0, c["id"])

    def test_hero_and_terrain_shapes(self):
        for c in self.matrix:
            for h in ("heroA", "heroB"):
                if c[h] is not None:
                    self.assertIsInstance(c[h], dict, c["id"])
                    for k in c[h]:
                        self.assertIn(k, ("attack", "defense"), c["id"])
            self.assertIn(c["terrain"], sm.TERRAINS, c["id"])

    def test_categories_cover_expected_buckets(self):
        cats = {c["category"] for c in self.matrix}
        for want in ("fixed_dmg", "tier", "qty", "hero", "terrain", "multi", "flags"):
            self.assertIn(want, cats)
        self.assertIn("terrain", cats)
        # every terrain label appears
        labels = {c["terrain"] for c in self.matrix if c["category"] == "terrain"}
        self.assertEqual(labels, set(sm.TERRAINS))

    def test_deterministic_for_same_seed(self):
        again = sm.build_matrix(target=220)
        self.assertEqual(self.matrix, again)

    def test_seed_changes_random_part(self):
        other = sm.build_matrix(seed=7, target=220)
        self.assertNotEqual(self.matrix, other)

    def test_is_rng_degenerate_true_for_fixed_damage_cells(self):
        cell = {"sideA": [[12, 10]], "sideB": [[139, 100]], "heroA": None,
                "heroB": None, "terrain": "dirt", "id": "x", "category": "fixed_dmg"}
        self.assertTrue(sm.is_rng_degenerate(cell, self.creatures))

    def test_is_rng_degenerate_false_for_variable_damage(self):
        cell = {"sideA": [[0, 100]], "sideB": [[0, 100]], "heroA": None,
                "heroB": None, "terrain": "dirt", "id": "x", "category": "tier"}
        self.assertFalse(sm.is_rng_degenerate(cell, self.creatures))

    def test_fixed_damage_creature_set_is_really_fixed(self):
        for cid in sm.FIXED_DMG:
            r = self.creatures[str(cid)]
            self.assertEqual(r["dmg_min"], r["dmg_max"], cid)

    def test_summary_counts(self):
        s = sm.summary(self.matrix)
        self.assertEqual(s["total"], len(self.matrix))
        self.assertEqual(sum(s["by_category"].values()), len(self.matrix))


if __name__ == "__main__":
    unittest.main()
