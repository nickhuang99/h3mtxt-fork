#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_build_explorer.py — Build Explorer 最小回归测试（stdlib unittest）。

固定 4 条手算验收：
  1) Castle 无贵重资源 -> Archer 第 8 天（marketplace, resourceSilo, fort,
     Guardhouse, Archers' Tower）—— 手算：起始 20000/20/20，每类矿1座日入
     1000金+2木+2矿；day1 marketplace(500+5木) -> day2 resourceSilo(5000+5矿)
     -> day3-5 攒钱攒矿 -> day6 fort(5000+20木+20矿) -> day7 Guardhouse(500+10矿)
     -> day8 Archers' Tower(1000+5木+5矿) ✓
  2) Castle 木材充足（木80）-> Cavalier 第 10 天 ✓
  3) 每日建造上限 1 座：3 天内最多 3 座
  4) 前提闭环：不建 fort 不可能有 dwellingLvl1

运行：python3 tools/build_explorer/tests/test_build_explorer.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import simulate as S  # noqa: E402

MINE_ALL = {"gold": 1, "wood": 1, "ore": 1, "mercury": 1, "sulfur": 1,
            "crystal": 1, "gems": 1}
NORMAL = {"gold": 20000, "wood": 20, "ore": 20, "mercury": 10, "sulfur": 10,
          "crystal": 10, "gems": 10}


class TestBuildExplorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b, cls.c, cls.m = S.load()
        cls.castle = cls.b["castle"]["buildings"]

    def _mine_vec(self, mines):
        return tuple(S.MINE_INCOME[r] * mines.get(r, 0) for r in S.RES)

    def test_archer_nomagic_day8(self):
        start = dict(NORMAL, mercury=0, sulfur=0, crystal=0, gems=0)
        r = S.simulate(self.castle, {"dwellingLvl2": True}, start,
                       self._mine_vec(MINE_ALL), max_day=30)
        self.assertIsNotNone(r)
        self.assertEqual(r["day"], 8)
        names = [s["building"] for s in r["order"]]
        self.assertEqual(names, ["marketplace", "resourceSilo", "fort",
                                 "dwellingLvl1", "dwellingLvl2"])

    def test_cavalier_woodrich_day10(self):
        start = dict(NORMAL, wood=80)
        r = S.simulate(self.castle, {"dwellingLvl6": True}, start,
                       self._mine_vec(MINE_ALL), max_day=40)
        self.assertIsNotNone(r)
        self.assertEqual(r["day"], 10)
        self.assertIn("dwellingLvl6", [s["building"] for s in r["order"]])

    def test_one_build_per_day(self):
        start = dict(NORMAL, wood=80)
        r = S.simulate(self.castle, {"dwellingLvl6": True}, start,
                       self._mine_vec(MINE_ALL), max_day=40)
        days = [s["day"] for s in r["order"]]
        self.assertEqual(len(days), len(set(days)), "two buildings on the same day")

    def test_dwelling_needs_fort_chain(self):
        # 起始资源给足也不行：不建 fort 拿不到 dwellingLvl1
        start = {"gold": 999999, "wood": 999, "ore": 999, "mercury": 999,
                 "sulfur": 999, "crystal": 999, "gems": 999}
        r = S.simulate(self.castle, {"dwellingLvl1": True}, start,
                       self._mine_vec(MINE_ALL), max_day=10)
        names = [s["building"] for s in r["order"]]
        self.assertLess(names.index("fort"), names.index("dwellingLvl1"))

    def test_economy_never_slower(self):
        # 开启可选经济建筑搜索，天数不得更差
        start = dict(NORMAL)
        a = S.simulate(self.castle, {"dwellingLvl7": True}, start,
                       self._mine_vec(MINE_ALL), max_day=60, economy=False)
        b = S.simulate(self.castle, {"dwellingLvl7": True}, start,
                       self._mine_vec(MINE_ALL), max_day=60, economy=True)
        self.assertIsNotNone(b)
        if a is not None:
            self.assertLessEqual(b["day"], a["day"])

    def test_data_integrity(self):
        # 9 族 × 14 住宅 + 兵种 126 = 9×14
        self.assertEqual(len(self.b), 9)
        self.assertEqual(sum(len(v["buildings"]) for v in self.b.values()), 343)
        self.assertEqual(sum(len(v) for v in self.c.values()), 126)
        for fac, bl in self.b.items():
            for lvl in range(1, 8):
                self.assertIn("dwellingLvl%d" % lvl, bl["buildings"])
                self.assertIn("dwellingUpLvl%d" % lvl, bl["buildings"])
                self.assertTrue(bl["buildings"]["dwellingLvl%d" % lvl]["cost"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
