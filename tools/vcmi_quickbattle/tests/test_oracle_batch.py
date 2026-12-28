#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for oracle_batch.py / oracle_repeat.py — pure logic, no VCMI.

The harness is exercised only through a fake executable (a tiny shell script
that echoes a canned JSON) so the tests run anywhere with zero dependencies.
"""
import json
import os
import stat
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import oracle_batch as ob     # noqa: E402
from tools.vcmi_quickbattle import oracle_repeat as orp   # noqa: E402


def _fake_harness(dirpath, body):
    path = os.path.join(dirpath, "fake_vcmi.sh")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("#!/bin/sh\ncat >/dev/null\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    return path


class OracleBatchUnitTest(unittest.TestCase):
    def test_run_python_shape(self):
        cell = {"id": "t", "category": "x", "sideA": [[13, 10]],
                "sideB": [[1, 100]], "heroA": None, "heroB": None,
                "terrain": "dirt"}
        r = ob.run_python(cell)
        self.assertEqual(set(r), {"winner", "rounds", "aliveA", "aliveB"})
        self.assertEqual(r["winner"], "A")

    def test_vcmi_input_only_carries_present_keys(self):
        cell = {"id": "t", "category": "x", "sideA": [[0, 1]],
                "sideB": [[0, 1]], "heroA": None, "heroB": {"attack": 2},
                "terrain": "snow"}
        doc = ob.vcmi_input(cell)
        self.assertNotIn("heroA", doc)
        self.assertEqual(doc["heroB"], {"attack": 2})
        self.assertEqual(doc["terrain"], "snow")

    def test_compare_fields(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        same = dict(py)
        self.assertTrue(all(ob.compare(py, same).values()))
        vc = {"winner": "B", "rounds": 4, "aliveA": 0, "aliveB": 2}
        c = ob.compare(py, vc)
        self.assertFalse(c["winner"])
        self.assertFalse(c["rounds"])
        self.assertFalse(c["alive"])
        self.assertFalse(c["joint"])

    def test_compare_rounds_only(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        vc = {"winner": "A", "rounds": 4, "aliveA": 5, "aliveB": 0}
        c = ob.compare(py, vc)
        self.assertTrue(c["winner"])
        self.assertTrue(c["alive"])
        self.assertFalse(c["joint"])

    def test_classify_identical_is_empty(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        self.assertEqual(ob.classify({}, py, dict(py), True), [])

    def test_classify_rng_when_damage_is_variable(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        vc = {"winner": "A", "rounds": 4, "aliveA": 5, "aliveB": 0}
        self.assertEqual(ob.classify({}, py, vc, rng_degenerate=False),
                         ["rng-per-hit-roll"])

    def test_classify_ai_when_damage_is_degenerate(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        vc = {"winner": "A", "rounds": 2, "aliveA": 5, "aliveB": 0}
        self.assertEqual(ob.classify({}, py, vc, rng_degenerate=True),
                         ["ai-depth"])

    def test_classify_records_spread(self):
        py = {"winner": "A", "rounds": 3, "aliveA": 5, "aliveB": 0}
        vc = {"winner": "A", "rounds": 2, "aliveA": 5, "aliveB": 0}
        c = ob.classify({}, py, vc, True, rng_spread=3)
        self.assertIn("ai-depth", c)
        self.assertIn("rng-spread(3)", c)

    def test_run_vcmi_parses_stdout(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake_harness(d, 'echo \'{"winner":"B","rounds":5,"aliveA":0,"aliveB":7}\'')
            cell = {"id": "t", "category": "x", "sideA": [[0, 1]],
                    "sideB": [[0, 1]], "heroA": None, "heroB": None,
                    "terrain": "dirt"}
            vc, err, dt = ob.run_vcmi(cell, exe, 1)
            self.assertIsNone(err)
            self.assertEqual(vc, {"winner": "B", "rounds": 5,
                                  "aliveA": 0, "aliveB": 7})

    def test_run_vcmi_retries_and_reports_error(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake_harness(d, 'echo "boom" >&2; exit 3')
            cell = {"id": "t", "category": "x", "sideA": [[0, 1]],
                    "sideB": [[0, 1]], "heroA": None, "heroB": None,
                    "terrain": "dirt"}
            vc, err, dt = ob.run_vcmi(cell, exe, 1, retries=1)
            self.assertIsNone(vc)
            self.assertIn("boom", err)

    def test_summarize_on_synthetic_rows(self):
        rows = [
            {"category": "a", "rng_degenerate": True,
             "python": {"winner": "A", "rounds": 2, "aliveA": 3, "aliveB": 0},
             "vcmi": {"winner": "A", "rounds": 2, "aliveA": 3, "aliveB": 0},
             "cmp": {"winner": True, "rounds": True, "alive": True,
                     "aliveA": True, "aliveB": True, "joint": True},
             "causes": [], "errors": [], "vcmi_spread": 1},
            {"category": "b", "rng_degenerate": False,
             "python": {"winner": "A", "rounds": 2, "aliveA": 3, "aliveB": 0},
             "vcmi": {"winner": "B", "rounds": 3, "aliveA": 0, "aliveB": 4},
             "cmp": {"winner": False, "rounds": False, "alive": False,
                     "aliveA": False, "aliveB": False, "joint": False},
             "causes": ["rng-per-hit-roll"], "errors": [], "vcmi_spread": 1},
            {"category": "a", "rng_degenerate": False,
             "python": {"winner": "A", "rounds": 2, "aliveA": 3, "aliveB": 0},
             "vcmi": None, "errors": ["x"]},
        ]
        s = ob.summarize(rows)
        self.assertEqual(s["n"], 2)
        self.assertEqual(s["overall"]["winner"], 1)
        self.assertEqual(s["overall"]["joint"], 1)
        self.assertEqual(s["cause_tally"], {"rng-per-hit-roll": 1})
        self.assertEqual(s["rng_degenerate_cells"]["n"], 1)
        self.assertEqual(s["rng_variable_cells"]["n"], 1)
        self.assertEqual(s["vcmi_errors"], 1)
        self.assertEqual(s["by_category"]["a"]["n"], 1)

    def test_summarize_empty_is_safe(self):
        s = ob.summarize([])
        self.assertEqual(s["n"], 0)

    def test_batch_writes_files_with_fake_harness(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake_harness(d, 'echo \'{"winner":"A","rounds":1,"aliveA":10,"aliveB":0}\'')
            out = os.path.join(d, "out")
            rc = ob.main(["--out", out, "--vcmi-run", exe, "--limit", "3",
                          "--quiet", "--repeats", "1"])
            self.assertEqual(rc, 0)
            for name in ("matrix.json", "results.jsonl", "summary.json"):
                self.assertTrue(os.path.exists(os.path.join(out, name)), name)
            rows = [json.loads(l) for l in
                    open(os.path.join(out, "results.jsonl"), encoding="utf-8")]
            self.assertEqual(len(rows), 3)
            self.assertTrue(all(r["vcmi"] for r in rows))
            s = json.load(open(os.path.join(out, "summary.json"), encoding="utf-8"))
            self.assertEqual(s["n"], 3)

    def test_skip_vcmi_marks_no_results(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out")
            rc = ob.main(["--out", out, "--limit", "2", "--skip-vcmi", "--quiet"])
            self.assertEqual(rc, 0)
            rows = [json.loads(l) for l in
                    open(os.path.join(out, "results.jsonl"), encoding="utf-8")]
            self.assertTrue(all(r["vcmi"] is None for r in rows))

    def test_repeat_probe_with_fake_harness(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake_harness(d, 'echo \'{"winner":"A","rounds":1,"aliveA":10,"aliveB":0}\'')
            out = os.path.join(d, "rep")
            rc = orp.main(["--out", out, "--vcmi-run", exe, "--cells", "2",
                           "--seeds", "2", "--repeats", "2"])
            self.assertEqual(rc, 0)
            doc = json.load(open(os.path.join(out, "repeat.json"), encoding="utf-8"))
            self.assertEqual(doc["summary"]["cells"], 2)
            self.assertEqual(doc["summary"]["same_seed_unstable_cells"], 0)


if __name__ == "__main__":
    unittest.main()
