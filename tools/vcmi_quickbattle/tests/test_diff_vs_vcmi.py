#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for diff_vs_vcmi.py (python-only side; no VCMI binary needed)."""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

def _load():
    path = os.path.join(HERE, "diff_vs_vcmi.py")
    spec = importlib.util.spec_from_file_location("diff_vs_vcmi", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

dvv = _load()

class DiffVsVcmiTest(unittest.TestCase):
    def test_scenario_count_at_least_10(self):
        self.assertGreaterEqual(len(dvv.SCENARIOS), 10)

    def test_python_side_all_run(self):
        for name, sideA, sideB, heroA, heroB in dvv.SCENARIOS:
            r = dvv.run_python(sideA, sideB, heroA, heroB)
            self.assertIn(r["winner"], ("A", "B", "mutual", "timeout"), name)
            self.assertGreaterEqual(r["rounds"], 1, name)
            self.assertGreaterEqual(r["aliveA"], 0, name)
            self.assertGreaterEqual(r["aliveB"], 0, name)

    def test_scenario_doc_matches_input_shape(self):
        doc = dvv.python_scenario_doc("x", [(13, 10)], [(1, 100)], {}, {})
        self.assertEqual(doc["sideA"], [(13, 10)])
        self.assertEqual(doc["sideB"], [(1, 100)])
        self.assertEqual(doc["name"], "x")

    def test_attribute_identical_vs_diff(self):
        a = {"winner": "A", "rounds": 1, "aliveA": 10, "aliveB": 0}
        self.assertEqual(dvv.attribute(a, dict(a)), [])
        b = {"winner": "B", "rounds": 5, "aliveA": 0, "aliveB": 30}
        causes = dvv.attribute(a, b)
        self.assertEqual(len(causes), 3)
        self.assertTrue(any("rng" in c for c in causes))
        self.assertTrue(any("AI depth" in c for c in causes))
        self.assertTrue(any("no spells" in c for c in causes))

    def test_python_only_returns_zero(self):
        self.assertEqual(dvv.main(["--python-only"]), 0)

    def test_missing_binary_is_reported(self):
        self.assertEqual(dvv.main(["--vcmi-bin", "/nonexistent/quickbattle"]), 2)
        self.assertEqual(dvv.main(["--vcmi-bin", "/nonexistent/quickbattle", "--allow-missing-vcmi"]), 0)

if __name__ == "__main__":
    unittest.main()
