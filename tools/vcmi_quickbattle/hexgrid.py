#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hexgrid.py — byte-faithful port of VCMI's BattleHex geometry.

Derived from VCMI (GNU GPL v2.0-or-later):
  * lib/battle/BattleHex.h        (BFIELD_WIDTH/HEIGHT, EDir, moveInDirection,
                                   getDistance, getXY/setXY, all hex constants)
  * lib/battle/BattleHex.cpp      (getClosestTile)
  * lib/battle/BattleHexArray.cpp (precalculateNeighbouringTiles,
                                   precalculateNeighbouringTilesDoubleWide)
  * lib/battle/Unit.cpp           (occupiedHex, getHexes, getSurroundingHexes)
  * lib/battle/AccessibilityInfo.cpp (accessible)
  * lib/battle/CBattleInfoCallback.cpp (getAccessibility L1299-1377,
                                   makeBFS L1394-1448, getFlyingReachability L1712-1727,
                                   battleGetAvailableHexes L624-655,
                                   isHexInFront L1940-1955, isToReverse L1962-2003)
  * lib/battle/ReachabilityInfo.h/cpp (Parameters, INFINITE_DIST, isReachable)
  * lib/CStack.cpp                (meleeAttackHexes L232-264)
  * config/gameConfig.json settings.combat.layouts.default

Zero dependencies (stdlib only).
"""
from collections import deque

# BattleHex.h L20-23
BFIELD_WIDTH = 17
BFIELD_HEIGHT = 11
BFIELD_SIZE = BFIELD_WIDTH * BFIELD_HEIGHT

# BattleHex.h L34-39 — siege / interaction constants
HERO_ATTACKER = 0
HERO_DEFENDER = BFIELD_WIDTH - 1
DESTRUCTIBLE_WALL_1 = 29
DESTRUCTIBLE_WALL_2 = 78
DESTRUCTIBLE_WALL_3 = 130
DESTRUCTIBLE_WALL_4 = 182
GATE_BRIDGE = 94
GATE_OUTER = 95
GATE_INNER = 96
INVALID = -1

CASTLE_CENTRAL_TOWER = -2
CASTLE_BOTTOM_TOWER = -3
CASTLE_UPPER_TOWER = -4

# BattleHex.h L62-77 — EDir
NONE = -1
TOP_LEFT = 0
TOP_RIGHT = 1
RIGHT = 2
BOTTOM_RIGHT = 3
BOTTOM_LEFT = 4
LEFT = 5
TOP = 6
BOTTOM = 7

HEXAGONAL_DIRECTIONS = (TOP_LEFT, TOP_RIGHT, RIGHT, BOTTOM_RIGHT, BOTTOM_LEFT, LEFT)

SIDE_ATTACKER = 0
SIDE_DEFENDER = 1

# ReachabilityInfo.h L28
INFINITE_DIST = 1000000

# EAccessibility (lib/battle/AccessibilityInfo.h) — only the values we model
E_ACCESSIBLE = 0
E_SIDE_COLUMN = 1
E_ALIVE_STACK = 2
E_OBSTACLE = 3
E_UNAVAILABLE = 4
E_GATE = 5


def is_valid(hex_):
    return 0 <= hex_ < BFIELD_SIZE


def get_x(hex_):
    return hex_ % BFIELD_WIDTH


def get_y(hex_):
    return hex_ // BFIELD_WIDTH


def xy_to_hex(x, y):
    if x < 0 or x >= BFIELD_WIDTH or y < 0 or y >= BFIELD_HEIGHT:
        raise ValueError("Hex at (%d, %d) is not valid!" % (x, y))
    return x + y * BFIELD_WIDTH


def is_available(hex_):
    """BattleHex.h L92-95: valid position not in first or last column."""
    return is_valid(hex_) and 0 < get_x(hex_) < BFIELD_WIDTH - 1


def move_in_direction(hex_, direction, has_to_be_valid=True):
    """BattleHex.h L147-183 moveInDirection."""
    x, y = get_x(hex_), get_y(hex_)
    odd = y % 2
    if direction == TOP_LEFT:
        nx, ny = (x - 1 if odd else x), y - 1
    elif direction == TOP_RIGHT:
        nx, ny = (x if odd else x + 1), y - 1
    elif direction == RIGHT:
        nx, ny = x + 1, y
    elif direction == BOTTOM_RIGHT:
        nx, ny = (x if odd else x + 1), y + 1
    elif direction == BOTTOM_LEFT:
        nx, ny = (x - 1 if odd else x), y + 1
    elif direction == LEFT:
        nx, ny = x - 1, y
    elif direction == NONE:
        return hex_
    else:
        raise RuntimeError("Disaster: wrong direction in BattleHex::operator+=")
    if nx < 0 or nx >= BFIELD_WIDTH or ny < 0 or ny >= BFIELD_HEIGHT:
        if has_to_be_valid:
            raise ValueError("Hex at (%d, %d) is not valid!" % (nx, ny))
        # VCMI BattleHex::setXY(x, y, hasToBeValid=false) still stores
        # hex = x + y*BFIELD_WIDTH (BattleHex.h L128-141) — out-of-range
        # coordinates can land on a different valid row.  Replicate verbatim.
        return nx + ny * BFIELD_WIDTH
    return nx + ny * BFIELD_WIDTH


def clone_in_direction(hex_, direction, has_to_be_valid=True):
    return move_in_direction(hex_, direction, has_to_be_valid)


def get_distance(hex1, hex2):
    """BattleHex.h L190-206 getDistance."""
    y1, y2 = get_y(hex1), get_y(hex2)
    x1 = get_x(hex1) + y1 // 2
    x2 = get_x(hex2) + y2 // 2
    xdst = x2 - x1
    ydst = y2 - y1
    if (xdst >= 0 and ydst >= 0) or (xdst < 0 and ydst < 0):
        return max(abs(xdst), abs(ydst))
    return abs(xdst) + abs(ydst)


def mutual_position(hex1, hex2):
    for d in HEXAGONAL_DIRECTIONS:
        try:
            if clone_in_direction(hex1, d, True) == hex2:
                return d
        except ValueError:
            continue
    return NONE


# ---- precomputed neighbourhoods (BattleHexArray.cpp L70-117) --------------

def _precompute_neighbouring_tiles():
    """BattleHexArray.cpp L35-54: checkAndPush requires isAvailable()."""
    res = {}
    for h in range(BFIELD_SIZE):
        out = []
        for d in HEXAGONAL_DIRECTIONS:
            n = clone_in_direction(h, d, False)
            if n is not None and is_available(n) and n not in out:
                out.append(n)
        res[h] = tuple(out)
    return res


_NEIGHBOURING = _precompute_neighbouring_tiles()


def get_neighbouring_tiles(hex_):
    """Valid AND available surrounding tiles (BattleHex.h L226)."""
    return _NEIGHBOURING.get(hex_, ())


def get_all_neighbouring_tiles(hex_):
    """All valid surrounding tiles (BattleHex.h L223; used by getAllNeighbouringTiles)."""
    out = []
    for d in HEXAGONAL_DIRECTIONS:
        n = clone_in_direction(hex_, d, False)
        if n is not None:
            out.append(n)
    return tuple(out)


def occupied_hex(pos, double_wide, side):
    """Unit.cpp L190-203."""
    if not double_wide:
        return INVALID
    if side == SIDE_ATTACKER:
        return pos - 1
    return pos + 1


def unit_hexes(pos, double_wide, side):
    """Unit.cpp L136-178 getHexes: the stack covers pos + occupiedHex(pos)."""
    if not is_valid(pos):
        return ()
    if not double_wide:
        return (pos,)
    other = occupied_hex(pos, double_wide, side)
    if not is_valid(other):
        return (pos,)
    return (pos, other)


def get_surrounding_hexes(pos, double_wide, side):
    """Unit.cpp L71-78 — 6 (or 8 for double-wide) surrounding tiles."""
    if not double_wide:
        return get_neighbouring_tiles(pos)
    # BattleHexArray.cpp L70-98 precalculateNeighbouringTilesDoubleWide
    hexes = []
    if side == SIDE_ATTACKER:
        other = pos - 1
        for d in (TOP_LEFT, TOP_RIGHT, RIGHT, BOTTOM_RIGHT, BOTTOM_LEFT):
            _push_available(hexes, clone_in_direction(pos, d, False))
        _push_available(hexes, clone_in_direction(other, BOTTOM_LEFT, False))
        _push_available(hexes, clone_in_direction(other, LEFT, False))
        _push_available(hexes, clone_in_direction(other, TOP_LEFT, False))
    else:
        other = pos + 1
        _push_available(hexes, clone_in_direction(pos, TOP_LEFT, False))
        for d in (TOP_LEFT, TOP_RIGHT, RIGHT, BOTTOM_RIGHT, BOTTOM_LEFT):
            _push_available(hexes, clone_in_direction(other, d, False))
        _push_available(hexes, clone_in_direction(pos, BOTTOM_LEFT, False))
        _push_available(hexes, clone_in_direction(pos, LEFT, False))
    return tuple(hexes)


def _push_available(lst, h):
    if h is not None and is_available(h) and h not in lst:
        lst.append(h)


def is_hex_in_front(hex1, test_hex, side):
    """CBattleInfoCallback.cpp L1940-1955."""
    mutual = mutual_position(hex1, test_hex)
    right = (BOTTOM_RIGHT, TOP_RIGHT, RIGHT)
    left = (BOTTOM_LEFT, TOP_LEFT, LEFT)
    if side == SIDE_ATTACKER:
        return mutual in right
    return mutual in left


def is_to_reverse(attacker_pos, attacker_side, defender_pos, defender_double_wide=False,
                  attacker_double_wide=False, defender_side=SIDE_DEFENDER):
    """CBattleInfoCallback.cpp L1962-2003 isToReverse (no double-wide case is
    the common path; the double-wide branches are ported too)."""
    if not is_valid(defender_pos) or not is_valid(attacker_pos):
        return False
    if attacker_pos < 0:
        return False
    if is_hex_in_front(attacker_pos, defender_pos, attacker_side):
        return False
    defender_other = defender_pos
    attacker_other = defender_pos
    if defender_double_wide:
        defender_other = occupied_hex(defender_pos, True, defender_side)
        if is_hex_in_front(attacker_pos, defender_other, attacker_side):
            return False
    if attacker_double_wide:
        attacker_other = occupied_hex(attacker_pos, True, attacker_side)
        if is_hex_in_front(attacker_other, defender_pos, attacker_side):
            return False
    if attacker_double_wide and defender_double_wide:
        if is_hex_in_front(attacker_other, defender_other, attacker_side):
            return False
    return True


# ---- Accessibility & BFS reachability ------------------------------------

def base_accessibility():
    """CBattleInfoCallback.cpp L1299-1377 (no fortifications / no battlefield type)."""
    acc = [E_ACCESSIBLE] * BFIELD_SIZE
    for y in range(BFIELD_HEIGHT):
        acc[xy_to_hex(BFIELD_WIDTH - 1, y)] = E_SIDE_COLUMN
        acc[xy_to_hex(0, y)] = E_SIDE_COLUMN
    return acc


def _tile_accessible(acc, tile, side):
    """AccessibilityInfo.cpp L17-35."""
    if not is_valid(tile):
        return False
    a = acc[tile]
    if a != E_ACCESSIBLE:
        if a != E_GATE or side != SIDE_DEFENDER:
            return False
    return True


def accessible(acc, tile, double_wide, side):
    """AccessibilityInfo.cpp L43-62."""
    if not is_valid(tile):
        return False
    if not _tile_accessible(acc, tile, side):
        return False
    if double_wide:
        other = occupied_hex(tile, double_wide, side)
        if not is_valid(other) or not _tile_accessible(acc, other, side):
            return False
    return True


def build_accessibility(stack_hexes, obstacles=()):
    """getAccessibility(): side columns, alive stacks, obstacles.
    stack_hexes: iterable of hexes occupied by alive stacks (both sides).
    obstacles: iterable of blocked hexes."""
    acc = base_accessibility()
    for h in stack_hexes:
        if is_available(h):
            acc[h] = E_ALIVE_STACK
    for h in obstacles:
        if is_valid(h):
            acc[h] = E_OBSTACLE
    return acc


def reachability(acc, start, double_wide, side, flying=False, known_accessible=None):
    """makeBFS (CBattleInfoCallback.cpp L1394-1448) and getFlyingReachability
    (L1712-1727).  Returns (distances list[BFIELD_SIZE], predecessors).
    `known_accessible` are the start hexes treated as accessible even when
    occupied by the moving stack itself (ReachabilityInfo.cpp L24)."""
    dist = [INFINITE_DIST] * BFIELD_SIZE
    pred = [INVALID] * BFIELD_SIZE
    if not is_valid(start):
        return dist, pred
    if known_accessible is None:
        known_accessible = unit_hexes(start, double_wide, side)
    known = set(known_accessible)

    if flying:
        for i in range(BFIELD_SIZE):
            if accessible(acc, i, double_wide, side):
                pred[i] = start
                dist[i] = get_distance(start, i)
        # the start tile itself is 0 in makeBFS; flying keeps getDistance(start,start)=0
        return dist, pred

    # makeBFS
    dist[start] = 0
    q = deque([start])
    while q:
        cur = q.popleft()
        # walking stack can't step past the obstacles (isInObstacle, ignoring known)
        if _in_obstacle(acc, cur, double_wide, side, known):
            continue
        cost = dist[cur] + 1
        for nb in get_neighbouring_tiles(cur):
            if accessible(acc, nb, double_wide, side) and cost < dist[nb]:
                q.append(nb)
                dist[nb] = cost
                pred[nb] = cur
    return dist, pred


def _in_obstacle(acc, hex_, double_wide, side, known):
    for h in unit_hexes(hex_, double_wide, side):
        if h in known:
            continue
        if acc[h] != E_ACCESSIBLE:
            # gate handled above as accessible; anything else (stack/obstacle/side) blocks
            if not (acc[h] == E_GATE and side == SIDE_DEFENDER):
                return True
    return False


def available_hexes(dist, unit_speed):
    """CBattleInfoCallback.cpp L624-655 battleGetAvailableHexes (no tactics)."""
    out = []
    for i in range(BFIELD_SIZE):
        if dist[i] >= INFINITE_DIST:
            continue
        if dist[i] <= unit_speed:
            out.append(i)
    return out


def melee_attack_hexes(attacker_pos, attacker_double_wide, attacker_side,
                       defender_pos, defender_double_wide, defender_side):
    """CStack.cpp L232-264 meleeAttackHexes(attacker, defender, attackerPos, defenderPos)."""
    if not is_valid(attacker_pos):
        return []
    if not is_valid(defender_pos):
        return []
    attacker_hexes = set(unit_hexes(attacker_pos, attacker_double_wide, attacker_side))
    defender_hexes = unit_hexes(defender_pos, defender_double_wide, defender_side)
    for d in defender_hexes:
        if d in attacker_hexes:
            return []
    attackable = set(get_surrounding_hexes(attacker_pos, attacker_double_wide, attacker_side))
    return [d for d in defender_hexes if d in attackable]


def is_melee_attack_possible(attacker_pos, attacker_double_wide, attacker_side,
                             defender_pos, defender_double_wide, defender_side):
    """CStack.cpp L266-271."""
    return bool(melee_attack_hexes(attacker_pos, attacker_double_wide, attacker_side,
                                   defender_pos, defender_double_wide, defender_side))


def get_closest_tile(side, initial_pos, hexes):
    """BattleHex.cpp L22-55."""
    if not hexes:
        return INVALID
    best_d = None
    closest = []
    for h in hexes:
        d = get_distance(initial_pos, h)
        if best_d is None or d < best_d:
            best_d = d
            closest = [h]
        elif d == best_d:
            closest.append(h)

    def key(h):
        x, y = get_x(h), get_y(h)
        xkey = x if side == SIDE_DEFENDER else -x
        return (xkey, -abs(y - get_y(initial_pos)))
    return min(closest, key=key)


# ---- default battle layout (config/gameConfig.json:624-697) ---------------

# attackerUnitsLoose / defenderUnitsLoose / Tight from settings.combat.layouts.default
_LAYOUT_DEFAULT = {
    ("attacker", "loose"): [
        [86], [35, 137], [35, 86, 137], [1, 69, 103, 171],
        [1, 35, 86, 137, 171], [1, 35, 69, 103, 137, 171],
        [1, 35, 69, 86, 103, 137, 171]],
    ("attacker", "tight"): [
        [86], [69, 103], [69, 86, 103], [35, 69, 103, 137],
        [35, 69, 86, 103, 137], [1, 35, 69, 103, 137, 171],
        [1, 35, 69, 86, 103, 137, 171]],
    ("defender", "loose"): [
        [100], [49, 151], [49, 100, 151], [15, 83, 117, 185],
        [15, 49, 100, 151, 185], [15, 49, 83, 117, 151, 185],
        [15, 49, 83, 100, 117, 151, 185]],
    ("defender", "tight"): [
        [100], [83, 117], [83, 100, 117], [49, 83, 117, 151],
        [49, 83, 100, 117, 151], [15, 49, 83, 117, 151, 185],
        [15, 49, 83, 100, 117, 151, 185]],
}


def default_positions(side_name, count, formation="loose"):
    """BattleSummon/ layout: BattleInfo.cpp L337-350 — slots taken in order from
    layouts.default.<side>Units<Loose|Tight>[count-1]."""
    table = _LAYOUT_DEFAULT[(side_name, formation)]
    count = max(1, min(count, 7))
    return list(table[count - 1])
