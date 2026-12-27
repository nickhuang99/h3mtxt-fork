#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_hexgrid.py — golden values for hexgrid.py, hand-computed from
lib/battle/BattleHex.h / BattleHexArray.cpp / Unit.cpp / ReachabilityInfo.cpp.

Run:  python3 -m unittest discover -s tools/vcmi_quickbattle/tests
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vcmi_quickbattle import hexgrid as hx  # noqa: E402


class TestConstants(unittest.TestCase):
    def test_field_size(self):
        # BattleHex.h L20-23: WIDTH 17, HEIGHT 11, SIZE 187
        self.assertEqual(hx.BFIELD_WIDTH, 17)
        self.assertEqual(hx.BFIELD_HEIGHT, 11)
        self.assertEqual(hx.BFIELD_SIZE, 187)

    def test_constants(self):
        # BattleHex.h L34-39, L42-49
        self.assertEqual(hx.GATE_BRIDGE, 94)
        self.assertEqual(hx.GATE_OUTER, 95)
        self.assertEqual(hx.GATE_INNER, 96)
        self.assertEqual(hx.DESTRUCTIBLE_WALL_1, 29)
        self.assertEqual(hx.INVALID, -1)


class TestCoordinates(unittest.TestCase):
    def test_xy_roundtrip(self):
        # BattleHex.h getX/getY: hex = x + y*17
        self.assertEqual(hx.xy_to_hex(1, 5), 86)
        self.assertEqual(hx.get_x(86), 1)
        self.assertEqual(hx.get_y(86), 5)
        self.assertEqual(hx.xy_to_hex(15, 5), 100)
        self.assertEqual(hx.get_x(100), 15)
        self.assertEqual(hx.get_y(100), 5)

    def test_available(self):
        # BattleHex.h L92-95: valid but not in first/last column
        self.assertTrue(hx.is_available(86))
        self.assertTrue(hx.is_available(100))
        self.assertFalse(hx.is_available(0))      # column 0
        self.assertFalse(hx.is_available(16))     # column 16
        self.assertFalse(hx.is_available(-1))     # INVALID
        self.assertFalse(hx.is_available(187))    # out of range

    def test_move_in_direction(self):
        # BattleHex.h L147-183 — hex 86 = (x=1, y=5), y odd:
        #   TOP_LEFT  (0,4)=68, TOP_RIGHT (1,4)=69, RIGHT (2,5)=87,
        #   BOTTOM_RIGHT (1,6)=103, BOTTOM_LEFT (0,6)=102, LEFT (0,5)=85
        self.assertEqual(hx.clone_in_direction(86, hx.TOP_LEFT, False), 68)
        self.assertEqual(hx.clone_in_direction(86, hx.TOP_RIGHT, False), 69)
        self.assertEqual(hx.clone_in_direction(86, hx.RIGHT, False), 87)
        self.assertEqual(hx.clone_in_direction(86, hx.BOTTOM_RIGHT, False), 103)
        self.assertEqual(hx.clone_in_direction(86, hx.BOTTOM_LEFT, False), 102)
        self.assertEqual(hx.clone_in_direction(86, hx.LEFT, False), 85)
        # y even (86+17=103 -> x=1,y=6): TOP_LEFT stays x -> 86, TOP_RIGHT x+1 -> 87
        self.assertEqual(hx.clone_in_direction(103, hx.TOP_LEFT, False), 86)
        self.assertEqual(hx.clone_in_direction(103, hx.TOP_RIGHT, False), 87)

    def test_out_of_range_raises_when_required(self):
        # 86 LEFT = 85 (x=0) is still valid; 85 LEFT = x=-1 -> out of range
        self.assertEqual(hx.move_in_direction(86, hx.LEFT, True), 85)
        with self.assertRaises(ValueError):
            hx.move_in_direction(85, hx.LEFT, True)
        # hasToBeValid=false stores hex = x + y*WIDTH verbatim (BattleHex.h L128-141)
        self.assertEqual(hx.move_in_direction(85, hx.LEFT, False), -1 + 5 * 17)


class TestDistance(unittest.TestCase):
    def test_distance(self):
        # BattleHex.h L190-206 getDistance
        self.assertEqual(hx.get_distance(86, 86), 0)
        self.assertEqual(hx.get_distance(86, 100), 14)   # (1,5) -> (15,5): 14
        self.assertEqual(hx.get_distance(86, 94), 8)
        self.assertEqual(hx.get_distance(86, 101), 15)
        self.assertEqual(hx.get_distance(86, 87), 1)
        self.assertEqual(hx.get_distance(100, 86), 14)

    def test_distance_symmetric(self):
        for a in (1, 18, 52, 86):
            for b in (5, 37, 99, 151):
                if hx.is_valid(a) and hx.is_valid(b):
                    self.assertEqual(hx.get_distance(a, b), hx.get_distance(b, a))


class TestNeighbours(unittest.TestCase):
    def test_neighbouring_tiles_only_available(self):
        # BattleHexArray.cpp precalculateNeighbouringTiles uses checkAndPush
        # which requires tile.isAvailable() (L69-76)
        n = hx.get_neighbouring_tiles(86)
        self.assertEqual(sorted(n), [69, 87, 103])

    def test_all_neighbouring_tiles(self):
        n = hx.get_all_neighbouring_tiles(86)
        self.assertEqual(sorted(n), [68, 69, 85, 87, 102, 103])

    def test_downward_double_wide_neighbours(self):
        # BattleHexArray.cpp L70-98 — ATTACKER side double-wide at 86:
        # pos-1 = 85; dirs 0..4 from 86 plus BOTTOM_LEFT/LEFT/TOP_LEFT from 85
        n = hx.get_surrounding_hexes(86, True, hx.SIDE_ATTACKER)
        # 86's TOP_LEFT=68(x=0) unavailable, TOP_RIGHT=69, RIGHT=87,
        # BOTTOM_RIGHT=103, BOTTOM_LEFT=102; from 85: BOTTOM_LEFT=84? (x=-1) no
        for h in n:
            self.assertTrue(hx.is_available(h))
        self.assertIn(69, n)
        self.assertIn(87, n)
        self.assertIn(103, n)


class TestMeleeAndReverse(unittest.TestCase):
    def test_melee_attack_hexes(self):
        # CStack.cpp L232-264: attacker at 94, defender at 76 -> adjacent?
        # 94 is in defender 76's surrounding (76-> (8,4); BOTTOM_RIGHT=94)
        self.assertEqual(hx.melee_attack_hexes(94, False, 0, 76, False, 1), [76])
        # attacker at 86, defender at 100 (dist 14) -> no
        self.assertEqual(hx.melee_attack_hexes(86, False, 0, 100, False, 1), [])
        # overlapping attacker/defender -> empty (L241-247)
        self.assertEqual(hx.melee_attack_hexes(86, False, 0, 86, False, 1), [])

    def test_is_hex_in_front(self):
        # CBattleInfoCallback.cpp L1940-1955: mutual position RIGHT is "front"
        # for ATTACKER, LEFT for DEFENDER
        self.assertTrue(hx.is_hex_in_front(86, 87, hx.SIDE_ATTACKER))
        self.assertFalse(hx.is_hex_in_front(86, 87, hx.SIDE_DEFENDER))
        self.assertTrue(hx.is_hex_in_front(86, 85, hx.SIDE_DEFENDER))


class TestReachability(unittest.TestCase):
    def test_bfs_from_layout_86(self):
        # makeBFS: side columns blocked; empty field
        acc = hx.base_accessibility()
        dist, pred = hx.reachability(acc, 86, False, 0, flying=False,
                                     known_accessible=(86,))
        # dist 1 from 86 → 69, 87, 103 (all available)
        self.assertEqual(dist[69], 1)
        self.assertEqual(dist[87], 1)
        self.assertEqual(dist[103], 1)
        # side column hex 0 unreachable
        self.assertEqual(dist[0], hx.INFINITE_DIST)
        # available hexes speed 4 from 86
        avail = hx.available_hexes(dist, 4)
        self.assertIn(86, avail)
        self.assertEqual(len(avail), len(set(avail)))
        self.assertTrue(all(dist[h] <= 4 for h in avail))

    def test_blocked_by_enemy(self):
        # defender at 100 blocks walking into 100 for the attacker
        acc = hx.build_accessibility([86, 100])
        acc[86] = hx.E_ACCESSIBLE
        dist, _ = hx.reachability(acc, 86, False, 0, flying=False,
                                  known_accessible=(86,))
        self.assertGreaterEqual(dist[100], hx.INFINITE_DIST // 2)
        # the moving stack's own hex must not block itself
        self.assertEqual(dist[86], 0)

    def test_flying_uses_hex_distance(self):
        acc = hx.build_accessibility([86])
        acc[86] = hx.E_ACCESSIBLE
        dist, _ = hx.reachability(acc, 86, False, 0, flying=True,
                                  known_accessible=(86,))
        self.assertEqual(dist[100], hx.get_distance(86, 100))

    def test_available_hexes_limits_by_speed(self):
        acc = hx.base_accessibility()
        dist, _ = hx.reachability(acc, 86, False, 0, flying=False,
                                  known_accessible=(86,))
        self.assertEqual(hx.available_hexes(dist, 0), [86])


class TestLayout(unittest.TestCase):
    def test_single_stack_positions(self):
        # config/gameConfig.json layouts.default: 1-stack attacker 86, defender 100
        self.assertEqual(hx.default_positions("attacker", 1), [86])
        self.assertEqual(hx.default_positions("defender", 1), [100])

    def test_seven_stack_positions(self):
        a = hx.default_positions("attacker", 7)
        d = hx.default_positions("defender", 7)
        self.assertEqual(a, [1, 35, 69, 86, 103, 137, 171])
        self.assertEqual(d, [15, 49, 83, 100, 117, 151, 185])
        for h in a + d:
            self.assertTrue(hx.is_available(h))


if __name__ == "__main__":
    unittest.main()
