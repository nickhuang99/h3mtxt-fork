#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for mechanisms.py and oracle_merge.py (pure stdlib, no VCMI)."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import mechanisms as mech   # noqa: E402
from tools.vcmi_quickbattle import oracle_batch as ob    # noqa: E402
from tools.vcmi_quickbattle import oracle_merge as om    # noqa: E402


class MechanismsTest(unittest.TestCase):
    def test_table_ids_exist_in_creatures_json(self):
        cre = json.load(open(os.path.join(ROOT, "tools", "vcmi_quickbattle",
                                          "creatures.json"), encoding="utf-8"))
        missing = [k for k in mech.UNIMPLEMENTED_BY_CREATURE if str(k) not in cre]
        self.assertEqual(missing, [])

    def test_every_listed_type_is_in_the_ability_list(self):
        allowed = set(mech.UNIMPLEMENTED_ABILITY_TYPES)
        for cid, types in mech.UNIMPLEMENTED_BY_CREATURE.items():
            for t in types:
                self.assertIn(t, allowed, cid)

    def test_cell_mechanics_unions_both_sides(self):
        cell = {"sideA": [[13, 1]], "sideB": [[54, 1]]}
        got = mech.cell_mechanics(cell)
        self.assertIn("SPELLCASTER", got)
        self.assertIn("LUCK", got)

    def test_cell_mechanics_empty_for_plain_creatures(self):
        cell = {"sideA": [[0, 10]], "sideB": [[139, 10]]}
        self.assertEqual(mech.cell_mechanics(cell), [])

    def test_cell_creatures_with_mechanics(self):
        cell = {"sideA": [[0, 10]], "sideB": [[136, 4]]}
        self.assertEqual(mech.cell_creatures_with_mechanics(cell), [136])

    def test_mechanisms_take_priority_in_classify(self):
        py = {"winner": "A", "rounds": 2, "aliveA": 1, "aliveB": 0}
        vc = {"winner": "B", "rounds": 3, "aliveA": 0, "aliveB": 1}
        causes = ob.classify({}, py, vc, rng_degenerate=False,
                             mechanisms=["TWO_HEX_ATTACK_BREATH"])
        self.assertTrue(causes[0].startswith("unimplemented-mechanic"))
        self.assertEqual(ob.primary_cause(causes), "unimplemented-mechanic")

    def test_primary_cause_falls_back_to_rng_or_ai(self):
        self.assertEqual(ob.primary_cause(["rng-per-hit-roll"]), "rng-per-hit-roll")
        self.assertEqual(ob.primary_cause(["ai-depth", "rng-spread(2)"]), "ai-depth")
        self.assertEqual(ob.primary_cause([]), "")


class MergeTest(unittest.TestCase):
    def _write(self, d, name, rows):
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), "w", encoding="utf-8") as fp:
            if name.endswith(".jsonl"):
                for r in rows:
                    fp.write(json.dumps(r) + "\n")
            else:
                json.dump(rows, fp)

    def test_merge_joins_full_and_multiseed(self):
        with tempfile.TemporaryDirectory() as d:
            full = os.path.join(d, "full")
            ms = os.path.join(d, "ms")
            base = {"id": "c1", "category": "tier", "input": {"sideA": [[0, 1]]},
                    "python": {"winner": "A", "rounds": 1, "aliveA": 1, "aliveB": 0},
                    "vcmi": {"winner": "A", "rounds": 1, "aliveA": 1, "aliveB": 0},
                    "cmp": {"winner": True, "rounds": True, "alive": True,
                            "aliveA": True, "aliveB": True, "joint": True},
                    "rng_degenerate": True, "mechanisms": [], "primary_cause": ""}
            m = dict(base)
            m.update({"vcmi_by_seed": {"1": {"winner": "A", "rounds": 1, "aliveA": 1, "aliveB": 0}},
                      "vcmi_support": ['{"aliveA": 1, "aliveB": 0, "rounds": 1, "winner": "A"}'],
                      "vcmi_distinct_over_seeds": 1,
                      "python_in_vcmi_support": True,
                      "python_winner_in_vcmi_support": True})
            self._write(full, "results.jsonl", [base])
            self._write(full, "matrix.json", {"summary": {"total": 1}})
            self._write(full, "summary.json", {"n": 1})
            self._write(ms, "results.jsonl", [m])
            self._write(ms, "summary.json", {"n": 1})
            doc = om.merge(full, ms, "")
            self.assertEqual(len(doc["cells"]), 1)
            c = doc["cells"][0]
            self.assertEqual(c["vcmi_by_seed"], {"1": {"winner": "A", "rounds": 1,
                                                       "aliveA": 1, "aliveB": 0}})
            self.assertTrue(c["python_in_vcmi_support"])
            self.assertIsNone(doc["repeat_probe"])

    def test_main_writes_compact_json(self):
        with tempfile.TemporaryDirectory() as d:
            full = os.path.join(d, "full")
            ms = os.path.join(d, "ms")
            base = {"id": "c1", "category": "tier", "input": {"sideA": [[0, 1]]},
                    "python": {"winner": "A", "rounds": 1, "aliveA": 1, "aliveB": 0},
                    "vcmi": {"winner": "A", "rounds": 1, "aliveA": 1, "aliveB": 0},
                    "cmp": {"winner": True, "rounds": True, "alive": True,
                            "aliveA": True, "aliveB": True, "joint": True},
                    "rng_degenerate": True, "mechanisms": [], "primary_cause": ""}
            self._write(full, "results.jsonl", [base])
            self._write(full, "matrix.json", {"summary": {"total": 1}})
            self._write(full, "summary.json", {"n": 1})
            self._write(ms, "results.jsonl", [base])
            self._write(ms, "summary.json", {"n": 1})
            out = os.path.join(d, "out.json")
            rc = om.main(["--full", full, "--multiseed", ms, "--out", out])
            self.assertEqual(rc, 0)
            doc = json.load(open(out, encoding="utf-8"))
            self.assertEqual(len(doc["cells"]), 1)


class AslrProbeTest(unittest.TestCase):
    def test_probe_cells_are_well_formed(self):
        from tools.vcmi_quickbattle import oracle_aslr_probe as ap
        self.assertGreaterEqual(len(ap.PROBE_CELLS), 4)
        for name, doc in ap.PROBE_CELLS:
            self.assertIn("sideA", doc, name)
            self.assertIn("sideB", doc, name)


if __name__ == "__main__":
    unittest.main()
