#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for oracle_probes.py (pure logic; VCMI is faked by a shell
script that echoes a canned JSON line, so the tests run anywhere)."""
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

from tools.vcmi_quickbattle import oracle_probes as op   # noqa: E402


def _fake(dirpath, body):
    path = os.path.join(dirpath, "fake.sh")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("#!/bin/sh\ncat >/dev/null\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    return path


class OracleProbesTest(unittest.TestCase):
    def test_constants_are_well_formed(self):
        self.assertGreaterEqual(len(op.TERRAINS), 4)
        for name, doc in op.TERRAIN_CELLS:
            self.assertIn("sideA", doc, name)
            self.assertIn("sideB", doc, name)
        for name, doc in op.REPEAT_DOCS:
            self.assertIn("sideA", doc, name)
            self.assertIn("sideB", doc, name)

    def test_main_writes_probes_json_with_fake_harness(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake(d, 'echo \'{"winner":"A","rounds":2,'
                           '"aliveA":5,"aliveB":0}\'')
            out = os.path.join(d, "out")
            rc = op.main(["--out", out, "--vcmi-run", exe, "--runs", "2"])
            self.assertEqual(rc, 0)
            doc = json.load(open(os.path.join(out, "probes.json"),
                                 encoding="utf-8"))
            self.assertEqual(doc["summary"]["terrain_cells"],
                             len(op.TERRAIN_CELLS))
            self.assertEqual(doc["summary"]["fixed_dmg_distinct"], 1)
            self.assertTrue(all(v == 1 for v in
                                doc["summary"]["repeat_distinct"].values()))
            for name in doc["terrain"]:
                self.assertEqual(doc["terrain"][name]["distinct_winners"],
                                 ["A"])

    def test_terrain_label_has_no_winner_effect_when_harness_ignores_it(self):
        """A harness that ignores the label must give one winner per cell."""
        with tempfile.TemporaryDirectory() as d:
            exe = _fake(d, 'echo \'{"winner":"B","rounds":1,'
                           '"aliveA":0,"aliveB":3}\'')
            res = op.probe_terrain(exe, 1, 1)
            for name in res:
                self.assertEqual(res[name]["distinct_winners"], ["B"])

    def test_failure_is_reported_not_swallowed(self):
        with tempfile.TemporaryDirectory() as d:
            exe = _fake(d, 'echo "boom" >&2; exit 3')
            r = op.one_run(exe, {"sideA": [[0, 1]], "sideB": [[0, 1]]}, 1)
            self.assertIn("error", r)


if __name__ == "__main__":
    unittest.main()
