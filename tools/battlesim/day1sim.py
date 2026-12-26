#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""day1sim.py — "day 1" reachability + first-battle estimate from h3mtxt map JSON.

Pipeline
--------
  h3m --h3mtxt--> map JSON (with // comments) --strip--> dict
    -> per-player starting hero + army
    -> movement-point BFS for DAY 1 (hero movement points from army speed,
       terrain/road costs from the wiki "Movement" page)
    -> list of reachable resource/chest/mine/town/monster objects
    -> for each reachable monster (and enemy garrison) run battlesim.quick_battle
       with the hero's attack/defense -> win/lose + survivors
    -> per-player "day 1 strength" summary

Movement model (wiki "Movement" page, table 2 "Movepoints consumption"):
  base move points by slowest creature speed (table 0):
     3:1500 4:1560 5:1630 6:1700 7:1760 8:1830 9:1900 10:1960 11+:2000
  cost per straight step = 100 * terrain%; diagonal 141 * terrain%.
    Dirt/Grass/Lava/Subterranean = 100%, Rough = 125%, Sand/Snow = 150%,
    Swamp = 175%; roads: Dirt 75%, Gravel 65%, Cobblestone 50%.
  This model is a documented approximation: it walks an orthogonal+diagonal
  grid with those costs and ignores pathfinding/flying/boat specifics.

Object semantics are those already measured for this repo's other tooling
(agentA-workspace/mapcheck.py):
  * blocked = passability bit 0 AND actionability bit 0 (monsters/guards are
    "passable after the fight")
  * is_ground=1 templates never block
  * town/hero cells are reachable
  * terrain 8 (Water) / 9 (Rock) are impassable
  * the object's footprint is the 6x8 bitmask with coordinates at its
    bottom-right tile: cell(i,j) = (x - 7 + j, y - 5 + i)

Usage:
  python3 day1sim.py <map.json|map.h3m> [--out OUT.json] [--json]
  python3 day1sim.py <map.h3m> --export <tmp.json>   (uses $H3MTXT binary)
"""
import argparse
import collections
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import battlesim  # noqa: E402

# ── h3m object class ids (src/h3mtxt/Map/Constants/ObjectClass.h) ────────────
CLS_ARTIFACT = 5
CLS_EVENT = 26
CLS_GARRISON = 33
CLS_HERO = 34
CLS_MINE = 53
CLS_MONSTER = 54
CLS_RANDOM_RESOURCE = 76
CLS_RANDOM_TOWN = 77
CLS_RESOURCE = 79
CLS_TOWN = 98
CLS_TREASURE_CHEST = 101
CLS_PANDORA = 6
CLS_CREATURE_BANK = 16
CLS_CREATURE_GEN = 17
CLS_REFUGEE = 78
CLS_SEA_CHEST = 82
CLS_WARRIOR_TOMB = 108
CLS_WAGON = 105
CLS_LEARNING_STONE = 100
CLS_TREE_OF_KNOWLEDGE = 102
CLS_SCHOOL_OF_WAR = 107

# secondary skill ids (src/h3mtxt/Map/Constants/SecondarySkillType.h)
SK_PATHFINDING = 0
SK_LOGISTICS = 2
SK_ARCHERY = 1
SK_OFFENSE = 22
SK_ARMORER = 23

# terrain ids (src/h3mtxt/Map/Constants/TerrainType.h)
TERRAIN_DIRT, TERRAIN_SAND, TERRAIN_GRASS, TERRAIN_SNOW, TERRAIN_SWAMP, \
    TERRAIN_ROUGH, TERRAIN_SUBTERRANEAN, TERRAIN_LAVA, TERRAIN_WATER, \
    TERRAIN_ROCK = range(10)
WATERISH = {TERRAIN_WATER, TERRAIN_ROCK}
TERRAIN_PCT = {
    TERRAIN_DIRT: 100, TERRAIN_GRASS: 100, TERRAIN_LAVA: 100,
    TERRAIN_SUBTERRANEAN: 100, TERRAIN_ROUGH: 125, TERRAIN_SAND: 150,
    TERRAIN_SNOW: 150, TERRAIN_SWAMP: 175,
}
# road types (src/h3mtxt/Map/Constants/RoadType.h)
ROAD_NONE, ROAD_DIRT, ROAD_GRAVEL, ROAD_COBBLE = 0, 1, 2, 3
ROAD_PCT = {ROAD_DIRT: 75, ROAD_GRAVEL: 65, ROAD_COBBLE: 50}
# slowest-creature-speed -> base movement points (wiki Movement, table 0)
BASE_MP = [(3, 1500), (4, 1560), (5, 1630), (6, 1700), (7, 1760),
           (8, 1830), (9, 1900), (10, 1960)]

# object class -> "what kind of reward / encounter"
REWARD_CLASSES = {
    CLS_RESOURCE: "resource", CLS_RANDOM_RESOURCE: "resource",
    CLS_TREASURE_CHEST: "chest", CLS_MINE: "mine",
    CLS_ARTIFACT: "artifact", CLS_PANDORA: "pandora_box",
    CLS_EVENT: "event", CLS_CREATURE_BANK: "creature_bank",
    CLS_CREATURE_GEN: "dwelling", CLS_REFUGEE: "refugee_camp",
    CLS_SEA_CHEST: "sea_chest", CLS_WARRIOR_TOMB: "warriors_tomb",
    CLS_WAGON: "wagon", CLS_LEARNING_STONE: "learning_stone",
    CLS_TREE_OF_KNOWLEDGE: "tree_of_knowledge", CLS_SCHOOL_OF_WAR: "school_of_war",
}

RESOURCE_NAMES = ["wood", "mercury", "ore", "sulfur", "crystal", "gems", "gold"]
COLOR_ORDER = ["red", "blue", "tan", "green", "orange", "purple", "teal", "pink"]


# ── loading ──────────────────────────────────────────────────────────────────
def load_json(path):
    """Load h3mtxt JSON with `//` comments stripped (RFC 8259 has no comments)."""
    with open(path, encoding="utf-8", errors="surrogateescape") as fp:
        text = fp.read()
    return json.loads(strip_json_comments(text))


def strip_json_comments(text):
    """Remove // line comments outside of JSON string literals."""
    out = []
    in_str = False
    esc = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


# ── map helpers ──────────────────────────────────────────────────────────────
class MapInfo:
    def __init__(self, j):
        self.j = j
        self.W = j["basic_info"]["map_size"]
        self.levels = 2 if j["basic_info"].get("has_two_levels") else 1
        self.tiles = j["tiles"]
        self.tm = j["objects_templates"]
        self.objs = j["objects"]
        self.heroes_by_id = _load_heroes_table()
        self._blocked, self._owned = self._build_blocked()
        self._obj_cells = self._index_object_cells()

    def _build_blocked(self):
        blocked = [set() for _ in range(self.levels)]
        owned = set()
        W, L = self.W, self.levels
        for o in self.objs:
            t = self.tm[o["template_idx"]]
            cls = t["object_class"]
            c = o["coordinates"]
            z = min(c.get("z", 0), L - 1)
            p = t.get("passability") or [255] * 6
            act = t.get("actionability") or [0] * 6
            for i, v in enumerate(p):
                for jj in range(8):
                    x = c["x"] - 7 + jj
                    y = c["y"] - 5 + i
                    if x < 0 or y < 0 or x >= W or y >= W:
                        continue
                    if cls in (CLS_TOWN, CLS_RANDOM_TOWN, CLS_HERO):
                        owned.add((z, x, y))
                        continue
                    if t.get("is_ground"):
                        continue
                    ps = (v >> jj) & 1
                    ac = (act[i] >> jj) & 1 if i < len(act) else 0
                    if not ps and not ac:
                        blocked[z].add((x, y))
        return blocked, owned

    def _index_object_cells(self):
        """object index -> list of (z, x, y) tiles it occupies."""
        out = []
        W, L = self.W, self.levels
        for o in self.objs:
            t = self.tm[o["template_idx"]]
            c = o["coordinates"]
            z = min(c.get("z", 0), L - 1)
            p = t.get("passability") or [255] * 6
            act = t.get("actionability") or [0] * 6
            cells = set()
            for i, v in enumerate(p):
                for jj in range(8):
                    x = c["x"] - 7 + jj
                    y = c["y"] - 5 + i
                    if 0 <= x < W and 0 <= y < W:
                        ps = (v >> jj) & 1
                        ac = (act[i] >> jj) & 1 if i < len(act) else 0
                        if ps or ac or t.get("is_ground"):
                            cells.add((z, x, y))
            if not cells:
                cells.add((z, c["x"], c["y"]))
            out.append(cells)
        return out

    def tile(self, z, x, y):
        ti = z * self.W * self.W + y * self.W + x
        if 0 <= ti < len(self.tiles):
            return self.tiles[ti]
        return None


def _load_heroes_table():
    p = os.path.join(HERE, "heroes-by-id.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fp:
            return json.load(fp)
    return {}


# ── objects → semantic records ───────────────────────────────────────────────
def _creature_stacks(arr):
    """[{type,quantity}] -> [(id, qty)] for type >= 0 and qty > 0."""
    out = []
    for c in arr or []:
        if not isinstance(c, dict):
            continue
        cid, q = c.get("type", -1), c.get("quantity", 0)
        if cid is not None and cid >= 0 and q:
            out.append((int(cid), int(q)))
    return out


def _monster_record(o, t):
    pr = o.get("properties") or {}
    cid = t.get("object_subclass", -1)
    qty = pr.get("quantity", 0)
    if qty == 0:
        qty = None  # random quantity (game: quantity MOD 4096, 0 = random)
    return {"kind": "monster", "creature": cid, "quantity": qty,
            "disposition": pr.get("disposition", 0),
            "never_flees": pr.get("never_flees", 0),
            "message": (pr.get("message_and_treasure") or {}).get("message", "")}


def _garrison_record(o, t):
    pr = o.get("properties") or {}
    return {"kind": "garrison", "owner": pr.get("owner", 255),
            "stacks": _creature_stacks(pr.get("creatures"))}


def _town_record(o, t):
    pr = o.get("properties") or {}
    return {"kind": "town", "owner": pr.get("owner", 255),
            "town_subclass": t.get("object_subclass", -1),
            "garrison": _creature_stacks(pr.get("garrison"))}


def _resource_record(o, t):
    pr = o.get("properties") or {}
    q = pr.get("quantity", 0)
    sub = t.get("object_subclass", 0)
    name = RESOURCE_NAMES[sub] if 0 <= sub < 7 else "unknown"
    if q == 0:
        return {"kind": "resource", "resource": name, "quantity": None,
                "random": True}
    if sub == 6:
        q *= 100  # h3m: gold quantity is stored in hundreds (doc h3m_specification)
    return {"kind": "resource", "resource": name, "quantity": int(q),
            "random": False}


def _chest_record(o, t):
    return {"kind": "chest"}


def _mine_record(o, t):
    pr = o.get("properties") or {}
    sub = t.get("object_subclass", -1)
    return {"kind": "mine", "owner": pr.get("owner", 255),
            "resource": RESOURCE_NAMES[sub] if 0 <= sub < 7 else "abandoned"}


def _guardians_record(o, t):
    pr = o.get("properties") or {}
    g = pr.get("guardians") or {}
    stacks = _creature_stacks(g.get("creatures"))
    return stacks


def describe_object(mi, idx):
    """Return a dict describing object idx (its class, coordinates, and payload)."""
    o = mi.objs[idx]
    t = mi.tm[o["template_idx"]]
    cls = t["object_class"]
    c = o["coordinates"]
    z = min(c.get("z", 0), mi.levels - 1)
    rec = {"index": idx, "class_id": cls, "x": c["x"], "y": c["y"], "z": z,
           "def": t.get("def", ""), "subclass": t.get("object_subclass")}
    if cls == CLS_MONSTER:
        rec.update(_monster_record(o, t))
    elif cls == CLS_GARRISON:
        rec.update(_garrison_record(o, t))
    elif cls in (CLS_TOWN, CLS_RANDOM_TOWN):
        rec.update(_town_record(o, t))
    elif cls in (CLS_RESOURCE, CLS_RANDOM_RESOURCE):
        rec.update(_resource_record(o, t))
    elif cls == CLS_TREASURE_CHEST:
        rec.update(_chest_record(o, t))
    elif cls == CLS_MINE:
        rec.update(_mine_record(o, t))
    elif cls in (CLS_ARTIFACT, CLS_PANDORA, CLS_EVENT, CLS_CREATURE_BANK,
                 CLS_CREATURE_GEN, CLS_REFUGEE, CLS_SEA_CHEST, CLS_WARRIOR_TOMB,
                 CLS_WAGON):
        rec.update({"kind": REWARD_CLASSES.get(cls, "object"),
                    "guardians": _guardians_record(o, t)})
    else:
        rec["kind"] = "object"
    return rec


# ── hero reconstruction ──────────────────────────────────────────────────────
def _exp_to_level(exp):
    """Exp -> hero level using the wiki 'Experience' table (1..74 + 75/88)."""
    table = [0, 0, 1000, 2000, 3200, 4600, 6200, 8000, 10000, 12200, 14700,
             17500, 20600, 24320, 28784, 34140, 40567, 48279, 57533, 68637,
             81961, 97949, 117134, 140156, 167782, 200933, 240714, 288451,
             345735, 414475, 496963, 595948, 714730, 857268, 1028313, 1233567,
             1479871, 1775435, 2130111, 2555722, 3066455, 3679334, 4414788,
             5297332, 6356384, 7627246, 9152280, 10982320, 13178368, 15813625,
             18975933, 22770702, 27324424, 32788890, 39346249, 47215079,
             56657675, 67988790, 81586128, 97902933, 117483099, 140979298,
             169174736, 203009261, 243610691, 292332407, 350798466, 420957736,
             505148860, 606178208, 727413425, 872895685, 1047474397,
             1256968851, 1508362195]
    lvl = 1
    for i, need in enumerate(table):
        if i >= 1 and exp >= need:
            lvl = i
    return lvl


def hero_info(mi, obj_idx, color):
    """Reconstruct one hero object: type, name, exp/level, skills, troops, primary."""
    o = mi.objs[obj_idx]
    pr = o.get("properties") or {}
    hid = pr.get("type", 255)
    tbl = mi.heroes_by_id.get(str(hid), {})
    name = pr.get("name") or tbl.get("name") or "Hero%d" % hid
    exp = pr.get("experience") or 0
    lvl = _exp_to_level(exp) if exp else 1
    skills = {}
    for sk in pr.get("secondary_skills") or []:
        skills[int(sk["type"])] = int(sk["level"])
    # default primary from hero class (wiki Hero_class); map custom overrides
    prim = list(tbl.get("primary", [1, 1, 1, 1]))
    if pr.get("primary_skills"):
        ps = pr["primary_skills"]
        prim = [ps.get("attack", prim[0]), ps.get("defense", prim[1]),
                ps.get("spell_power", prim[2]), ps.get("knowledge", prim[3])]
    # levels above 1 add one primary skill each.  The wiki primary_probs are
    # the *chance* to raise each skill; we take the expected value, i.e. a
    # fractional bonus distributed by probability (documented approximation).
    if lvl > 2 and tbl.get("primary_probs"):
        p29 = tbl["primary_probs"].get("2-9", [25, 25, 25, 25])
        for k in range(2, min(lvl, 9) + 1):
            for i in range(4):
                prim[i] += p29[i] / 100.0
        p10 = tbl["primary_probs"].get("10+", [25, 25, 25, 25])
        for k in range(10, lvl + 1):
            for i in range(4):
                prim[i] += p10[i] / 100.0
    # troops: map custom army or default starting troops (wiki hero page)
    if pr.get("creatures"):
        troops = _creature_stacks(pr.get("creatures"))
    else:
        troops = []
        for st in tbl.get("starting_troops", []):
            # Expected value: min + 0.5*(max-min) for "Always", scaled by the
            # probability for conditional slots (e.g. 3/4, 1/4).
            prob = 1.0
            p = st.get("prob", "Always")
            if "/" in p:
                a, b = p.split("/")
                prob = float(a) / float(b)
            elif p.isdigit():
                prob = float(p)
            qty = int(round((st["min"] + st["max"]) / 2.0 * prob))
            if qty > 0:
                troops.append((st["creature"], qty))
    return {
        "color": color,
        "object_index": obj_idx,
        "type": hid,
        "name": name,
        "class": tbl.get("class"),
        "town": tbl.get("town"),
        "experience": exp,
        "level": lvl,
        "secondary_skills": skills,
        "primary": prim,
        "attack": int(prim[0]) if prim else 1,
        "defense": int(prim[1]) if prim else 1,
        "troops": troops,
        "troops_source": "map custom" if pr.get("creatures") else "wiki default",
        "x": o["coordinates"]["x"], "y": o["coordinates"]["y"],
        "z": min(o["coordinates"].get("z", 0), mi.levels - 1),
    }


# ── movement points ──────────────────────────────────────────────────────────
def slowest_speed(mi, hero):
    sp = None
    for cid, q in hero["troops"]:
        try:
            c = battlesim.table().get(cid)
        except KeyError:
            continue
        sp = c["speed"] if sp is None else min(sp, c["speed"])
    return sp if sp is not None else 3


def base_movement_points(speed):
    for s, mp in BASE_MP:
        if speed <= s:
            return mp
    return 2000


# Pathfinding: reduces terrain penalty on rough/sand/snow/swamp
# (wiki "Pathfinding": basic -25%, advanced -50%, expert -75% of the penalty;
# expert treats all those terrains as grass).
PATHFINDING_REDUCE = {1: 0.25, 2: 0.50, 3: 0.75}


def step_cost(mi, z, x, y, hero):
    """Movement cost to enter (z,x,y): step 100 * terrain%/road%; diagonal 141%."""
    t = mi.tile(z, x, y)
    if t is None:
        return 100
    road = t.get("road_type", 0)
    if road in ROAD_PCT:
        pct = ROAD_PCT[road]
    else:
        terr = t.get("terrain_type", TERRAIN_GRASS)
        pct = TERRAIN_PCT.get(terr, 100)
        lvl = (hero or {}).get("secondary_skills", {}).get(SK_PATHFINDING, 0)
        red = PATHFINDING_REDUCE.get(lvl, 0.0)
        if red and pct > 100:
            pct = 100 + (pct - 100) * (1.0 - red)
    return 100.0 * pct / 100.0


def hero_mp(mi, hero):
    """Stop-movement-points cap for day 1 (excluding Logistics, documented)."""
    sp = slowest_speed(mi, hero)
    return base_movement_points(sp)


def reachable_tiles(mi, sx, sy, sz, mp, hero=None, diagonal=True):
    """Dijkstra on tiles with movement cost; returns { (z,x,y): cost }."""
    W, L = mi.W, mi.levels
    blocked = mi._blocked
    owned = mi._owned

    def walkable(z, x, y):
        if not (0 <= x < W and 0 <= y < W):
            return False
        if (z, x, y) in owned:
            return True
        if (x, y) in blocked[z]:
            return False
        t = mi.tile(z, x, y)
        if t is not None and t.get("terrain_type") in WATERISH:
            return False
        return True

    dist = {(sz, sx, sy): 0.0}
    import heapq
    heap = [(0.0, sz, sx, sy)]
    moves = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    if diagonal:
        moves += [(1, 1), (-1, 1), (1, -1), (-1, -1)]
    while heap:
        d, z, x, y = heapq.heappop(heap)
        if d > dist.get((z, x, y), 1e18):
            continue
        for dx, dy in moves:
            nx, ny = x + dx, y + dy
            if not walkable(z, nx, ny):
                continue
            c = step_cost(mi, z, nx, ny, hero)
            if dx and dy:
                c *= 1.41   # wiki Movement: diagonal = sqrt(2)
            nd = d + c
            if nd <= mp and nd < dist.get((z, nx, ny), 1e18):
                dist[(z, nx, ny)] = nd
                heapq.heappush(heap, (nd, z, nx, ny))
    return dist


# ── day-1 simulation ─────────────────────────────────────────────────────────
def _object_by_class(mi, classes):
    return [i for i, o in enumerate(mi.objs)
            if mi.tm[o["template_idx"]]["object_class"] in classes]


def _touchable(mi, idx, z, reach, rng=1):
    """True if any tile of object idx is within `rng` tiles (Chebyshev) of a reached tile."""
    cells = mi._obj_cells[idx]
    for (cz, cx, cy) in cells:
        if cz != z:
            continue
        for dx in range(-rng, rng + 1):
            for dy in range(-rng, rng + 1):
                if (z, cx + dx, cy + dy) in reach:
                    return True
    return False


def _battle_record(stacks, hero):
    """Run quick_battle for a hero army vs the monster stacks.  Returns dict."""
    sideA = [(cid, q) for cid, q in hero["troops"]]
    sideB = []
    for cid, q in stacks:
        try:
            battlesim.table().get(cid)
        except KeyError:
            continue
        sideB.append((cid, q))
    if not sideA or not sideB:
        return {"winner": "unknown", "rounds": None, "aliveA": 0, "aliveB": 0,
                "reason": "hero has no troops" if not sideA else "no valid defender",
                "stacksA": [], "stacksB": []}
    heroA = {"attack": hero["attack"], "defense": hero["defense"]}
    r = battlesim.quick_battle(sideA, sideB, heroA=heroA)
    # per-stack survivors (hero army start qty -> survivors)
    survivors = []
    for st in r["stacksA"]:
        survivors.append({"id": st["id"], "name": st["name"], "qty": st["qty"]})
    return {
        "winner": r["winner"], "rounds": r["rounds"],
        "aliveA": r["aliveA"], "aliveB": r["aliveB"],
        "hero_troops": [{"id": cid, "qty": q} for cid, q in sideA],
        "defender": [{"id": cid, "qty": q} for cid, q in sideB],
        "survivors": survivors,
    }


def _ai_value_of(stacks):
    total = 0.0
    for cid, q in stacks:
        try:
            total += battlesim.table().get(cid)["ai_value"] * q
        except KeyError:
            pass
    return total


def _army_strength(stacks, attack, defense):
    """Wiki "Army strength": sum(AI values) * sqrt((Attack*0.05+1)*(Defense*0.05+1))."""
    ai = _ai_value_of(stacks)
    return ai * math.sqrt((attack * 0.05 + 1.0) * (defense * 0.05 + 1.0))


def _hero_from_placeholder(mi, color, pl):
    """Reconstruct a hero that has no map object (spawned at game start).

    Uses players.<color>.starting_hero.type + heroes-by-id.json (wiki default
    starting troops and class primary skills).  Position = the player's owned
    town (town object with properties.owner == color index), or main_town.
    """
    st = pl.get("starting_hero") or {}
    hid = st.get("type", 255)
    tbl = mi.heroes_by_id.get(str(hid)) if hid != 255 else None
    # find the player's owned town (or main_town coordinates)
    owner_idx = COLOR_ORDER.index(color)
    town = None
    mt = pl.get("main_town") or {}
    mc = mt.get("coordinates") or {}
    for i, o in enumerate(mi.objs):
        t = mi.tm[o["template_idx"]]
        if t["object_class"] not in (CLS_TOWN, CLS_RANDOM_TOWN):
            continue
        pr = o.get("properties") or {}
        if pr.get("owner") == owner_idx:
            town = o
            break
    if town is None and mc:
        return None
    if town is None:
        return None
    c = town["coordinates"]
    if hid == 255:
        # random starting hero: use the first class-matching hero?  We have no
        # class info, so use a neutral placeholder with wiki-nothing troops.
        name = "RandomHero"
        prim = [1, 1, 1, 1]
        troops = []
        tbl = {}
    else:
        tbl = tbl or {}
        name = st.get("name") or tbl.get("name") or "Hero%d" % hid
        prim = list(tbl.get("primary", [1, 1, 1, 1]))
        troops = []
        for stt in tbl.get("starting_troops", []):
            prob = 1.0
            p = stt.get("prob", "Always")
            if "/" in p:
                a, b = p.split("/")
                prob = float(a) / float(b)
            qty = int(round((stt["min"] + stt["max"]) / 2.0 * prob))
            if qty > 0:
                troops.append((stt["creature"], qty))
    return {
        "color": color,
        "object_index": None,
        "type": hid,
        "name": name,
        "class": tbl.get("class") if tbl else None,
        "town": tbl.get("town") if tbl else None,
        "experience": 0,
        "level": 1,
        "secondary_skills": {},
        "primary": prim,
        "attack": int(prim[0]),
        "defense": int(prim[1]),
        "troops": troops,
        "troops_source": "wiki default",
        "x": c["x"], "y": c["y"],
        "z": min(c.get("z", 0), mi.levels - 1),
    }


def _player_record(mi, color, pl):
    """Find the player's starting hero object(s) owned by this player."""
    try:
        owner_idx = COLOR_ORDER.index(color)
    except ValueError:
        return []
    out = []
    for i, o in enumerate(mi.objs):
        t = mi.tm[o["template_idx"]]
        if t["object_class"] != CLS_HERO:
            continue
        pr = o.get("properties") or {}
        if pr.get("owner") == owner_idx:
            out.append(i)
    return out


def sim_map(mi, verbose=False):
    """Run the day-1 simulation for all playable players."""
    j = mi.j
    result = {
        "map": j["basic_info"].get("name", ""),
        "size": mi.W,
        "levels": mi.levels,
        "difficulty": j["basic_info"].get("difficulty"),
        "format": j.get("format"),
        "players": {},
    }
    for color, pl in (j.get("players") or {}).items():
        if not isinstance(pl, dict):
            continue
        if not (pl.get("can_be_human") or pl.get("can_be_computer")):
            continue
        hero_objs = _player_record(mi, color, pl)
        players_rec = {
            "can_be_human": bool(pl.get("can_be_human")),
            "can_be_computer": bool(pl.get("can_be_computer")),
            "heroes": [],
            "reachable": {}, "resources": [], "towns": [], "battles": [],
            "notes": [],
        }
        # Prefer the starting hero: player's starting_hero.type matches hero type
        st_type = (pl.get("starting_hero") or {}).get("type")
        chosen = None
        for hi in hero_objs:
            pr = mi.objs[hi].get("properties") or {}
            if st_type is not None and pr.get("type") == st_type:
                chosen = hi
                break
        if chosen is None and hero_objs:
            chosen = hero_objs[0]
        if chosen is None:
            # The map does not place an object for this player's starting hero
            # (starting_hero.type is 255 = random, or the hero spawns at game
            # start in the player's main town).  Fall back to the player's
            # owned town and reconstruct the hero from the wiki default table.
            hero = _hero_from_placeholder(mi, color, pl)
            if hero is None:
                players_rec["notes"].append(
                    "no hero object owned by this player and no owned town to "
                    "spawn at (starting hero type %r)" % (st_type,))
                result["players"][color] = players_rec
                continue
            players_rec["notes"].append(
                "hero not placed as a map object; reconstructed from "
                "starting_hero type %r at the player's owned town" % (st_type,))
            chosen = None
        else:
            hero = hero_info(mi, chosen, color)
        players_rec["heroes"].append(hero)
        sx, sy, sz = hero["x"], hero["y"], hero["z"]
        mp = hero_mp(mi, hero)
        reach = reachable_tiles(mi, sx, sy, sz, mp, hero)
        hero["reachable_tiles"] = len(reach)
        hero["movement_points"] = mp
        hero["slowest_speed"] = slowest_speed(mi, hero)
        hero["army_strength"] = round(
            _army_strength(hero["troops"], hero["attack"], hero["defense"]), 1)
        # objects touchable on day 1
        for idx in range(len(mi.objs)):
            if not _touchable(mi, idx, sz, reach):
                continue
            rec = describe_object(mi, idx)
            kind = rec.get("kind")
            if kind == "monster":
                cid, qty = rec["creature"], rec["quantity"]
                if qty is None:
                    rec["battle"] = {"winner": "unknown", "rounds": None,
                                     "aliveA": None, "aliveB": None,
                                     "reason": "random quantity (quantity=0)"}
                else:
                    rec["battle"] = _battle_record([(cid, qty)], hero)
                rec.pop("guardians", None)
                players_rec["battles"].append(rec)
            elif kind == "garrison":
                owner = rec.get("owner", 255)
                if rec["stacks"] and owner != COLOR_ORDER.index(color):
                    rec["battle"] = _battle_record(rec["stacks"], hero)
                    players_rec["battles"].append(rec)
            elif kind == "town":
                rec["is_own"] = (rec.get("owner") == COLOR_ORDER.index(color))
                players_rec["towns"].append(rec)
            elif kind in ("resource", "chest", "mine", "artifact", "pandora_box",
                          "event", "creature_bank", "dwelling", "refugee_camp",
                          "sea_chest", "warriors_tomb", "wagon",
                          "learning_stone", "tree_of_knowledge", "school_of_war"):
                players_rec["resources"].append(rec)
        players_rec["reachable"] = {
            "tiles": len(reach),
            "movement_points": mp,
            "slowest_creature_speed": slowest_speed(mi, hero),
        }
        result["players"][color] = players_rec
    return result


def load_map(path):
    if path.endswith(".h3m"):
        raise SystemExit("pass a h3mtxt-exported .json (export first: "
                         "h3mtxt <map.h3m> <map.json>)")
    return MapInfo(load_json(path))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day-1 reachability + battle sim from h3mtxt JSON")
    ap.add_argument("map_json", help="h3mtxt-exported map JSON (comments allowed)")
    ap.add_argument("--out", help="write the full result JSON here")
    ap.add_argument("--json", action="store_true", help="print full JSON to stdout")
    args = ap.parse_args(argv)
    mi = load_map(args.map_json)
    res = sim_map(mi)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for color, p in res["players"].items():
            h = p["heroes"][0] if p["heroes"] else None
            if not h:
                print("%-8s (no hero) %s" % (color, "; ".join(p["notes"])))
                continue
            wins = sum(1 for b in p["battles"] if b.get("battle", {}).get("winner") == "A")
            losses = sum(1 for b in p["battles"] if b.get("battle", {}).get("winner") == "B")
            print("%-8s hero=%s lvl=%d troops=%d tiles=%d battles=%d (win %d / lose %d) "
                  "towns=%d resources=%d" %
                  (color, h["name"], h["level"], len(h["troops"]),
                   p["reachable"]["tiles"], len(p["battles"]), wins, losses,
                   len(p["towns"]), len(p["resources"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
