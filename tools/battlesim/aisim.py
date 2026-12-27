#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""aisim.py — coarse AI-player layer on top of day1sim + battlesim.

What it is
----------
Given an h3mtxt map JSON, simulate N days of a *coarse-grained* expansion race:
every playable player (human or AI) has heroes that walk to nearby rewards
(resources / mines / chests / artifacts / low-guard targets) inside their
daily movement budget, fight with ``battlesim.quick_battle``, collect gold and
occasionally hire a new hero.  AI players pick one of three roles:

  builder   — stays near its towns, develops, explores less, hires few heroes
  explorer  — hires more heroes, earns gold, explores, moderate fighting
  fighter   — seeks fights (higher guard tolerance), captures more

AI role precedence: explicit map ``players.<color>.behavior``
(1 Warrior=fighter, 2 Builder=builder, 3 Explorer=explorer) when non-zero;
``0 Random`` falls back to a deterministic per-map hash → role.

Difficulty (wiki "Difficulty level" / official strategy guide, h3mtxt
``basic_info.difficulty`` 0..4):
  level  name        max AI heroes  world hero cap  human start  AI start
  0      Easy        (2)            8               30000        5000
  1      Normal      3              12 (11)         20000        7500
  2      Hard        4              15 (14)         15000        10000
  3      Expert      5              18              10000        10000
  4      Impossible  6              21 (20)         0            10000
The "max AI heroes" column is the per-AI-player hire limit; "(n)" is the 1999
official guide's number where it differs from the later wiki table (the wiki
table is used by default; ``DIFFICULTY_NOTES``).

This is a **coarse model**, not the game engine: see README "aisim 口径与局限".

Zero dependency: Python standard library only.  Does not modify
battlesim.py / day1sim.py APIs (imports them read-only).

Usage:
  python3 aisim.py <map.json> [--days 28] [--json] [--out out.json]
  python3 aisim.py <map.json> --verdict     # one-line verdict only
  python3 aisim.py --describe-roles
"""
import argparse
import hashlib
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import battlesim  # noqa: E402
import day1sim  # noqa: E402

# ── roles ────────────────────────────────────────────────────────────────────
ROLE_BUILDER = "builder"
ROLE_EXPLORER = "explorer"
ROLE_FIGHTER = "fighter"
ROLES = (ROLE_BUILDER, ROLE_EXPLORER, ROLE_FIGHTER)

# Behavior field in h3m (PlayerBehavior.h): 0 Random, 1 Warrior, 2 Builder,
# 3 Explorer.  (4 Human is not used by the editor.)
BEHAVIOR_TO_ROLE = {0: None, 1: ROLE_FIGHTER, 2: ROLE_BUILDER, 3: ROLE_EXPLORER}

# Role behaviour knobs (coarse model; documented in README).
ROLE_CFG = {
    ROLE_BUILDER: {
        "explore_radius": 8,       # tiles searched for targets per hero/day
        "fight_ratio": 0.70,       # accept guard if army_strength*ratio > guard
        "hire_heroes": 0.55,       # chance to hire a second hero if gold allows
        "max_targets_per_day": 3,
        "town_focus": 0.6,         # fraction of hero days reserved for home
        "explore_weight": 1.0,
    },
    ROLE_EXPLORER: {
        "explore_radius": 12,
        "fight_ratio": 0.85,
        "hire_heroes": 0.90,
        "max_targets_per_day": 4,
        "town_focus": 0.2,
        "explore_weight": 1.6,
    },
    ROLE_FIGHTER: {
        "explore_radius": 10,
        "fight_ratio": 1.15,       # more willing to take risky fights
        "hire_heroes": 0.70,
        "max_targets_per_day": 4,
        "town_focus": 0.3,
        "explore_weight": 1.3,
    },
}

# ── difficulty table ────────────────────────────────────────────────────────
DIFFICULTY = {
    0: {"name": "Easy", "max_ai_heroes": 0, "world_hero_cap": 8,
        "human_gold": 30000, "ai_gold": 5000, "ai_gold_bonus": -0.25},
    1: {"name": "Normal", "max_ai_heroes": 3, "world_hero_cap": 12,
        "human_gold": 20000, "ai_gold": 7500, "ai_gold_bonus": 0.0},
    2: {"name": "Hard", "max_ai_heroes": 4, "world_hero_cap": 15,
        "human_gold": 15000, "ai_gold": 10000, "ai_gold_bonus": 0.0},
    3: {"name": "Expert", "max_ai_heroes": 5, "world_hero_cap": 18,
        "human_gold": 10000, "ai_gold": 10000, "ai_gold_bonus": 0.25},
    4: {"name": "Impossible", "max_ai_heroes": 6, "world_hero_cap": 21,
        "human_gold": 0, "ai_gold": 10000, "ai_gold_bonus": 0.50},
}
DIFFICULTY_NOTES = (
    "max_ai_heroes / world_hero_cap from the wiki 'Difficulty level' page "
    "(2024 revision): Easy no per-AI cap listed (world cap 9), Normal 3/12, "
    "Hard 4/15, Expert 5/18, Impossible 6/21. The 1999 official strategy "
    "guide gives 2/8, 3/11, 4/14, 5/14, 6/20. We use the wiki table by "
    "default; for Easy we set max_ai_heroes=0 meaning 'unlisted' (no extra "
    "per-AI cap beyond the world cap)."
)

# ── coarse economy constants ─────────────────────────────────────────────────
START_GOLD_HUMAN = {0: 30000, 1: 20000, 2: 15000, 3: 10000, 4: 0}
START_GOLD_AI = {0: 5000, 1: 7500, 2: 10000, 3: 10000, 4: 10000}
START_RES = {0: 30, 1: 20, 2: 15, 3: 10, 4: 0}
AI_RES = {0: 5, 1: 10, 2: 15, 3: 15, 4: 15}
GOLD_PER_DAY_BASE = 1000          # town hall + 1st hero; see README
GOLD_PER_HERO_UPKEEP = 0           # ignored (coarse)
HIRE_COST = 500                    # tavern hire cost
HIRE_RES = 10                      # tavern extra wood cost (coarse: wood only)
MAX_HIRE_PER_DAY = 2
# AI resource multipliers from difficulty (wiki: AI gets production bonus).
AI_GOLD_BONUS = {0: -0.25, 1: 0.0, 2: 0.0, 3: 0.25, 4: 0.50}

# Map object classes already known from day1sim.
CLS_MONSTER = day1sim.CLS_MONSTER
CLS_MINE = day1sim.CLS_MINE
CLS_RESOURCE = day1sim.CLS_RESOURCE
CLS_RANDOM_RESOURCE = day1sim.CLS_RANDOM_RESOURCE
CLS_CHEST = day1sim.CLS_TREASURE_CHEST
CLS_ARTIFACT = day1sim.CLS_ARTIFACT
CLS_EVENT = day1sim.CLS_EVENT
CLS_TOWN = day1sim.CLS_TOWN
CLS_RANDOM_TOWN = day1sim.CLS_RANDOM_TOWN
CLS_HERO = day1sim.CLS_HERO
CLS_GARRISON = day1sim.CLS_GARRISON
CLS_PANDORA = day1sim.CLS_PANDORA
CLS_CREATURE_BANK = day1sim.CLS_CREATURE_BANK
CLS_CREATURE_GEN = day1sim.CLS_CREATURE_GEN
CLS_REFUGEE = day1sim.CLS_REFUGEE
CLS_SEA_CHEST = day1sim.CLS_SEA_CHEST
CLS_WARRIOR_TOMB = day1sim.CLS_WARRIOR_TOMB
CLS_WAGON = day1sim.CLS_WAGON
CLS_LEARNING_STONE = day1sim.CLS_LEARNING_STONE
CLS_TREE = day1sim.CLS_TREE_OF_KNOWLEDGE
CLS_SCHOOL = day1sim.CLS_SCHOOL_OF_WAR

REWARD_KINDS = ("resource", "chest", "mine", "artifact", "pandora_box", "event",
                "creature_bank", "dwelling", "refugee_camp", "sea_chest",
                "warriors_tomb", "wagon", "learning_stone",
                "tree_of_knowledge", "school_of_war")


# ── helpers ──────────────────────────────────────────────────────────────────
def _player_role(color, pl, seed):
    """Determine an AI player's role (or None for a human player).

    Map behaviour: 0=Random -> deterministic hash by color+seed; 1 Warrior ->
    fighter; 2 Builder -> builder; 3 Explorer -> explorer.
    """
    if pl.get("can_be_human") and not pl.get("can_be_computer"):
        return None
    if pl.get("can_be_human") and pl.get("can_be_computer") == 0:
        return None
    beh = pl.get("behavior", 0) or 0
    role = BEHAVIOR_TO_ROLE.get(int(beh))
    if role:
        return role
    h = hashlib.sha1(("%s:%s" % (seed, color)).encode("utf-8")).hexdigest()
    return ROLES[int(h[:8], 16) % 3]


def _is_human_player(pl):
    return bool(pl.get("can_be_human"))


def _player_gold_start(is_human, diff, level):
    return (START_GOLD_HUMAN.get(diff, 10000) if is_human
            else START_GOLD_AI.get(diff, 10000))


def _creature_name(cid):
    try:
        return battlesim.table().get(cid)["name"]
    except KeyError:
        return str(cid)


def _ai_value_of(stacks):
    total = 0.0
    for cid, q in stacks:
        try:
            total += battlesim.table().get(cid)["ai_value"] * q
        except KeyError:
            pass
    return total


def _hero_strength(h, stacks=None):
    """Wiki 'army strength' formula for hero h (optionally replaced troops)."""
    troops = h["troops"] if stacks is None else stacks
    atk, dfn = h["attack"], h["defense"]
    return _ai_value_of(troops) * math.sqrt((atk * 0.05 + 1.0) * (dfn * 0.05 + 1.0))


def _spread_targets(mi, cx, cy, cz, radius, role_cfg, taken):
    """Yield nearby target object indices within Manhattan radius (grid scan).

    Cheap heuristic: scans object coordinates directly (no Dijkstra per day),
    filters by (x,y) window and a per-role explore radius.  Objects already
    taken are skipped.  The tower order is by distance then index, deterministic.
    """
    out = []
    r = radius
    for idx, o in enumerate(mi.objs):
        if idx in taken:
            continue
        t = mi.tm[o["template_idx"]]
        cls = t["object_class"]
        c = o["coordinates"]
        z = min(c.get("z", 0), mi.levels - 1)
        if z != cz:
            continue
        d = abs(c["x"] - cx) + abs(c["y"] - cy)
        if d <= r:
            out.append((d, idx, cls))
    out.sort()
    return out


def _object_payload(mi, idx):
    """Light payload for an object: kind, resource, quantity, guard."""
    rec = day1sim.describe_object(mi, idx)
    kind = rec.get("kind")
    o = mi.objs[idx]
    t = mi.tm[o["template_idx"]]
    cls = t["object_class"]
    info = {"index": idx, "kind": kind, "class": cls,
            "x": rec["x"], "y": rec["y"], "z": rec["z"],
            "monster": None, "reward": None, "guard": None,
            "owner": rec.get("owner")}
    if cls == CLS_MONSTER:
        info["monster"] = (rec.get("creature"), rec.get("quantity"))
        info["reward"] = ("exp", rec.get("quantity") or 0)
    elif cls in (CLS_RESOURCE, CLS_RANDOM_RESOURCE):
        info["reward"] = (rec.get("resource"), rec.get("quantity"))
    elif cls == CLS_CHEST:
        info["reward"] = ("gold", 500)   # treasure chest value coarse
    elif cls == CLS_MINE:
        info["reward"] = ("mine", rec.get("resource"))
    elif cls in (CLS_ARTIFACT, CLS_PANDORA, CLS_EVENT, CLS_CREATURE_BANK,
                 CLS_CREATURE_GEN, CLS_REFUGEE, CLS_SEA_CHEST,
                 CLS_WARRIOR_TOMB, CLS_WAGON):
        g = rec.get("guardians") or []
        if g:
            info["guard"] = g
    return info


def _reward_gain(info):
    """Return (resource_name, qty) granted on pickup, or None."""
    r = info.get("reward")
    if not r:
        return None
    rn, q = r
    if rn in ("wood", "mercury", "ore", "sulfur", "crystal", "gems", "gold"):
        if q is None:
            return (rn, 250) if rn != "gold" else ("gold", 500)
        return (rn, int(q))
    if rn == "mine":
        return ("mine", 1)
    return None


def _new_hero_from_stub(mi, color, pl, stub_index, random_hero_pool):
    """Construct a coarse hero for hire/placeholder: level-1, wiki default troops."""
    owner_idx = day1sim.COLOR_ORDER.index(color)
    # pick a hero type from the map's heroes array / availability pool
    hid = None
    hs = pl.get("heroes") or []
    if stub_index < len(hs) and isinstance(hs[stub_index], dict):
        hid = hs[stub_index].get("type")
    if hid is None:
        hid = random_hero_pool.get(color)
    if hid is None or hid == 255:
        hid = 0
    tbl = mi.heroes_by_id.get(str(hid), {})
    prim = list(tbl.get("primary", [1, 1, 1, 1]))
    troops = []
    for st in tbl.get("starting_troops", []):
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
        "color": color, "type": hid, "name": tbl.get("name") or ("Hero%d" % hid),
        "class": tbl.get("class"), "town": tbl.get("town"),
        "experience": 0, "level": 1, "secondary_skills": {},
        "primary": prim, "attack": int(prim[0]) if prim else 1,
        "defense": int(prim[1]) if prim else 1,
        "troops": troops, "troops_source": "wiki default (hired)",
        "x": None, "y": None, "z": None, "object_index": None,
    }


def _player_heroes(mi, color, pl):
    """All hero objects owned by color (not just the starting one)."""
    try:
        owner_idx = day1sim.COLOR_ORDER.index(color)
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


def _owned_town(mi, color):
    try:
        owner_idx = day1sim.COLOR_ORDER.index(color)
    except ValueError:
        return None
    for i, o in enumerate(mi.objs):
        t = mi.tm[o["template_idx"]]
        if t["object_class"] not in (CLS_TOWN, CLS_RANDOM_TOWN):
            continue
        pr = o.get("properties") or {}
        if pr.get("owner") == owner_idx:
            c = o["coordinates"]
            return (c["x"], c["y"], min(c.get("z", 0), mi.levels - 1))
    return None


def _spawn_pos(mi, color, pl):
    """Hero spawn position: owned town if any, else main_town, else None."""
    tp = _owned_town(mi, color)
    if tp:
        return tp
    mt = pl.get("main_town") or {}
    mc = mt.get("coordinates") or {}
    if mc:
        return (mc["x"], mc["y"], min(mc.get("z", 0), mi.levels - 1))
    return None


def _hero_fight(hero, defender):
    sideA = [(c, q) for c, q in hero["troops"] if q > 0]
    sideB = [(c, q) for c, q in defender if q > 0]
    if not sideA or not sideB:
        return {"winner": "unknown", "rounds": 0, "aliveA": 0, "aliveB": 0}
    heroA = {"attack": hero["attack"], "defense": hero["defense"]}
    r = battlesim.quick_battle(sideA, sideB, heroA=heroA)
    surv = []
    for st in r["stacksA"]:
        if st["qty"] > 0:
            surv.append((st["id"], st["qty"]))
    return {"winner": r["winner"], "rounds": r["rounds"],
            "aliveA": r["aliveA"], "aliveB": r["aliveB"], "survivors": surv}


# ── simulation ───────────────────────────────────────────────────────────────
def simulate_map(mi, days=28, seed=None, verbose=False, difficulty=None):
    """Run N days of coarse expansion for all playable players in MapInfo mi.

    Returns a dict:
      map, size, difficulty, days, players: {color: {...daily,..., verdict}},
      verdict: aggregate for the map.
    """
    j = mi.j
    bi = j.get("basic_info") or {}
    diff = bi.get("difficulty", 1)
    if diff is None or not (0 <= int(diff) <= 4):
        diff = 1
    diff = int(diff) if difficulty is None else int(difficulty)
    dcfg = DIFFICULTY.get(diff, DIFFICULTY[1])
    if seed is None:
        seed = j.get("basic_info", {}).get("name", "") or "map"
    rng = random.Random(seed)

    playable = {}
    for color, pl in (j.get("players") or {}).items():
        if not isinstance(pl, dict):
            continue
        if not (pl.get("can_be_human") or pl.get("can_be_computer")):
            continue
        playable[color] = pl

    # world hero cap state
    world_heroes = 0
    for color in playable:
        world_heroes += len(_player_heroes(mi, color, playable[color]))

    # per-player state
    states = {}
    for color, pl in playable.items():
        is_human = _is_human_player(pl)
        role = None if is_human else _player_role(color, pl, seed)
        gold = _player_gold_start(is_human, diff, pl.get("can_be_human"))
        if not is_human:
            gold = START_GOLD_AI.get(diff, 10000)
        res = START_RES.get(diff, 10) if is_human else AI_RES.get(diff, 10)
        heroes = []
        for oi in _player_heroes(mi, color, pl):
            h = day1sim.hero_info(mi, oi, color)
            h["alive"] = True
            h["hired"] = False
            heroes.append(h)
        if not heroes:
            # placeholder from starting_hero at player's town
            h = day1sim._hero_from_placeholder(mi, color, pl)
            if h is None:
                sp = _spawn_pos(mi, color, pl)
                if sp is None:
                    sp = (0, 0, 0)
                h = _new_hero_from_stub(mi, color, pl, 0, {})
                h["x"], h["y"], h["z"] = sp
            h["alive"] = True
            h["hired"] = False
            h["_placeholder"] = True
            heroes.append(h)
        states[color] = {
            "color": color, "is_human": is_human, "role": role,
            "gold": gold, "wood": res, "res": res,
            "heroes": heroes, "hired_count": len(heroes),
            "taken": set(), "days": [], "battle_log": [],
            "first_battle_day": None, "first_win_day": None,
            "hero_losses": 0, "battles": 0, "wins": 0,
            "peak_strength": 0.0, "final_strength": 0.0,
            "gold_earned": 0, "notes": [],
        }
        # mark heroes' starting positions taken
        for h in heroes:
            if h.get("object_index") is not None:
                states[color]["taken"].add(h["object_index"])

    random_hero_pool = {}
    for color, pl in playable.items():
        hs = [x.get("type") for x in (pl.get("heroes") or [])
              if isinstance(x, dict) and x.get("type") not in (None, 255)]
        random_hero_pool[color] = hs[0] if hs else 0

    # run days
    for day in range(1, days + 1):
        for color, st in states.items():
            pl = playable[color]
            role_cfg = ROLE_CFG.get(st["role"], ROLE_CFG[ROLE_FIGHTER])
            if st["is_human"]:
                # human modeled as a moderate explorer (same knobs as explorer)
                role_cfg = ROLE_CFG[ROLE_EXPLORER]

            # daily gold income: town halls + hero count + mines captured
            gold_income = GOLD_PER_DAY_BASE
            mines = st.get("mines", 0)
            if mines:
                gold_income += mines * 1000
            if not st["is_human"]:
                bonus = AI_GOLD_BONUS.get(diff, 0.0)
                gold_income = int(gold_income * (1.0 + bonus))
            st["gold"] += gold_income
            st["gold_earned"] += gold_income

            # day events: zero-cost day-0 timed events applied to players
            if day == 1:
                for ev in (j.get("timed_events") or []):
                    try:
                        affects = ev.get("affected_players") or {}
                        if not affects.get(color, True):
                            continue
                        if (ev.get("day_of_first_occurence", 0) or 0) != 0:
                            continue
                        g = (ev.get("resources") or {}).get("gold", 0)
                        if g:
                            st["gold"] += int(g)
                    except Exception:
                        pass

            day_actions = {"day": day, "heroes": [], "events": []}
            day_strength = 0.0
            day_targets = 0
            hero_strength_before = sum(_hero_strength(h) for h in st["heroes"])

            # hiring: AI roles may hire extra heroes subject to difficulty caps
            # and the world hero cap.
            if not st["is_human"]:
                max_cap = dcfg["max_ai_heroes"]
                role_hire = role_cfg["hire_heroes"]
                want_hire = (len(st["heroes"]) < (max_cap if max_cap else 99)
                             and rng.random() < role_hire)
                if want_hire and world_heroes < dcfg["world_hero_cap"]:
                    # only 1 hire per player per day, limit MAX_HIRE_PER_DAY
                    hire_n = 1 if (st["gold"] >= HIRE_COST and st["wood"] >= HIRE_RES) else 0
                    if day == 1:
                        hire_n = 0   # tavern hire starts day 2 (coarse)
                    for _ in range(hire_n):
                        st["gold"] -= HIRE_COST
                        st["wood"] -= HIRE_RES
                        sp = _spawn_pos(mi, color, pl)
                        h = _new_hero_from_stub(mi, color, pl, len(st["heroes"]),
                                                random_hero_pool)
                        h["x"], h["y"], h["z"] = sp if sp else (0, 0, 0)
                        h["alive"] = True
                        h["hired"] = True
                        st["heroes"].append(h)
                        world_heroes += 1
                        day_actions["events"].append("hired_hero day=%d" % day)
                        if verbose:
                            print("day %d: %s hired %s" % (day, color, h["name"]))

            # each hero acts: pick nearby targets and resolve
            for h in st["heroes"]:
                if not h.get("alive"):
                    continue
                if h.get("x") is None:
                    sp = _spawn_pos(mi, color, pl)
                    h["x"], h["y"], h["z"] = sp if sp else (0, 0, 0)
                strength = _hero_strength(h)
                if not h["troops"]:
                    day_actions["heroes"].append({
                        "hero": h["name"], "actions": 0, "note": "no troops"})
                    continue
                # build candidate list (monsters/rewards within role radius)
                cands = _spread_targets(mi, h["x"], h["y"], h["z"],
                                        role_cfg["explore_radius"], role_cfg,
                                        st["taken"])
                acted = 0
                moved_to = None
                for d, idx, cls in cands:
                    if acted >= role_cfg["max_targets_per_day"]:
                        break
                    if idx in st["taken"]:
                        continue
                    o = mi.objs[idx]
                    t = mi.tm[o["template_idx"]]
                    # skip own/other heroes, towns handled separately
                    if cls == CLS_HERO:
                        continue
                    info = _object_payload(mi, idx)
                    if cls == CLS_MONSTER:
                        cid, qty = info["monster"]
                        if cid is None or qty is None or qty <= 0:
                            continue
                        try:
                            c = battlesim.table().get(cid)
                        except KeyError:
                            continue
                        guard_str = _ai_value_of([(cid, qty)]) * math.sqrt(
                            (c["attack"] * 0.05 + 1.0) *
                            (c["defense"] * 0.05 + 1.0))
                        # gate by role fight_ratio
                        if strength * (role_cfg["fight_ratio"]) <= guard_str:
                            continue
                        if h["level"] and h.get("level", 1) > 60:
                            continue
                        fb = _hero_fight(h, [(cid, qty)])
                        st["battles"] += 1
                        if st["first_battle_day"] is None:
                            st["first_battle_day"] = day
                        if fb["winner"] == "A":
                            st["wins"] += 1
                            if st["first_win_day"] is None:
                                st["first_win_day"] = day
                            st["battle_log"].append({
                                "day": day, "hero": h["name"],
                                "enemy": "%s x%d" % (_creature_name(cid), qty),
                                "result": "win", "rounds": fb["rounds"],
                                "aliveA": fb["aliveA"], "aliveB": fb["aliveB"]})
                            h["troops"] = fb["survivors"]
                            exp_gain = _ai_value_of([(cid, qty)]) // 10
                            h["experience"] = (h.get("experience") or 0) + exp_gain
                            st["taken"].add(idx)
                            st["gold"] += 100
                            acted += 1
                            day_actions["events"].append(
                                "win_%s_x%d day=%d" % (
                                    _creature_name(cid), qty, day))
                            moved_to = (info["x"], info["y"], info["z"])
                        elif fb["winner"] == "B":
                            # hero loses army: hero survives if no troops left
                            st["battle_log"].append({
                                "day": day, "hero": h["name"],
                                "enemy": "%s x%d" % (_creature_name(cid), qty),
                                "result": "loss", "rounds": fb["rounds"],
                                "aliveA": fb["aliveA"], "aliveB": fb["aliveB"]})
                            h["troops"] = []
                            h["alive"] = False
                            st["hero_losses"] += 1
                            day_actions["events"].append(
                                "lose_vs_%s_x%d day=%d" % (
                                    _creature_name(cid), qty, day))
                            break
                        else:
                            # timeout/mutual: take losses but keep going
                            if fb["aliveA"] > 0:
                                h["troops"] = fb["survivors"]
                            acted += 1
                    elif cls in (CLS_RESOURCE, CLS_RANDOM_RESOURCE,
                                 CLS_CHEST, CLS_MINE):
                        gain = _reward_gain(info)
                        if gain:
                            rn, q = gain
                            if rn == "gold":
                                st["gold"] += q
                            elif rn == "mine":
                                st["mines"] = st.get("mines", 0) + 1
                                st["gold"] += 500
                            elif rn in ("wood", "ore", "mercury", "sulfur",
                                        "crystal", "gems"):
                                if rn == "wood":
                                    st["wood"] += q
                            st["taken"].add(idx)
                            acted += 1
                            moved_to = (info["x"], info["y"], info["z"])
                    else:
                        if info.get("guard"):
                            # guarded artifact/bank etc.: fight the guard
                            g = info["guard"]
                            guard_str = _ai_value_of(g) * 1.1
                            if strength * role_cfg["fight_ratio"] > guard_str:
                                fb = _hero_fight(h, g)
                                st["battles"] += 1
                                if st["first_battle_day"] is None:
                                    st["first_battle_day"] = day
                                if fb["winner"] == "A":
                                    st["wins"] += 1
                                    h["troops"] = fb["survivors"]
                                    st["taken"].add(idx)
                                    st["gold"] += 500
                                    acted += 1
                                    moved_to = (info["x"], info["y"], info["z"])
                                elif fb["winner"] == "B":
                                    h["alive"] = False
                                    h["troops"] = []
                                    st["hero_losses"] += 1
                                    break
                        else:
                            st["taken"].add(idx)
                            acted += 1
                            moved_to = (info["x"], info["y"], info["z"])
                if moved_to:
                    h["x"], h["y"], h["z"] = moved_to
                day_actions["heroes"].append({
                    "hero": h["name"], "actions": acted,
                    "strength": round(_hero_strength(h), 1)})
                day_targets += acted

            alive_heroes = [h for h in st["heroes"] if h.get("alive") and h["troops"]]
            day_strength = sum(_hero_strength(h) for h in alive_heroes)
            st["peak_strength"] = max(st["peak_strength"], day_strength)
            st["final_strength"] = day_strength
            st["days"].append({
                "day": day,
                "gold": st["gold"],
                "wood": st["wood"],
                "heroes": len(alive_heroes),
                "hired": sum(1 for h in st["heroes"] if h.get("hired")),
                "strength": round(day_strength, 1),
                "actions": day_targets,
                "events": day_actions["events"],
            })

    # verdict per player and for the map
    verdict_map = _verdicts(states, mi, diff)
    players_out = {}
    for color, st in states.items():
        players_out[color] = {
            "is_human": st["is_human"],
            "role": st["role"],
            "difficulty": DIFFICULTY[diff]["name"],
            "heroes_start": len(st["heroes"]) - st["hired_count"],
            "heroes_final": len([h for h in st["heroes"]
                                 if h.get("alive") and h["troops"]]),
            "hired": sum(1 for h in st["heroes"] if h.get("hired")),
            "gold_final": st["gold"],
            "gold_earned": st["gold_earned"],
            "battles": st["battles"],
            "wins": st["wins"],
            "hero_losses": st["hero_losses"],
            "first_battle_day": st["first_battle_day"],
            "first_win_day": st["first_win_day"],
            "peak_strength": round(st["peak_strength"], 1),
            "final_strength": round(st["final_strength"], 1),
            "daily": st["days"],
            "verdict": verdict_map["players"].get(color),
            "battle_log": st["battle_log"],
        }
    return {
        "map": bi.get("name", ""),
        "size": mi.W,
        "levels": mi.levels,
        "difficulty": diff,
        "difficulty_name": dcfg["name"],
        "days": days,
        "players": players_out,
        "verdict": verdict_map,
    }


def _verdicts(states, mi, diff):
    """Decide dead_end / likely_human_loss / balanced_unknown per player + map.

    口径 (see README '判定口径'):
      dead_end        : a player has no alive troops at the end (and no path to
                        any gold/monster it can beat) — expansion is stuck.
      likely_human_loss : a human player's final strength is < 50% of the
                        strongest AI player's final strength (or it lost all
                        battles).  This is what an AI-favoured map produces.
      balanced_unknown: everything else (within the coarse model's resolution
                        we cannot say it is unbalanced).
    """
    all_final = {c: s["final_strength"] for c, s in states.items()}
    ai_final = {(c, s["final_strength"]) for c, s in states.items()
                if not s["is_human"]}
    strongest_ai = max([v for _, v in ai_final] or [0.0])
    strongest_any = max(all_final.values()) if all_final else 0.0
    pv = {}
    for c, s in states.items():
        alive_troops = any(h.get("alive") and h["troops"] for h in s["heroes"])
        if not alive_troops and s["battles"] > 0:
            pv[c] = "dead_end"
        elif (s["is_human"] and strongest_ai > 0
              and s["final_strength"] < 0.5 * strongest_ai):
            pv[c] = "likely_human_loss"
        else:
            pv[c] = "balanced_unknown"
    humans = [c for c, s in states.items() if s["is_human"]]
    if any(pv[c] == "dead_end" for c in states):
        map_v = "dead_end"
    elif any(pv[c] == "likely_human_loss" for c in humans):
        map_v = "likely_human_loss"
    else:
        map_v = "balanced_unknown"
    return {"players": pv, "map": map_v,
            "strongest_ai_final": round(strongest_ai, 1),
            "strongest_final": round(strongest_any, 1)}


def load_map(path):
    if path.endswith(".h3m"):
        raise SystemExit("pass an h3mtxt-exported .json (h3mtxt <map.h3m> <map.json>)")
    return day1sim.load_map(path)


def describe_roles():
    lines = []
    for r in ROLES:
        cfg = ROLE_CFG[r]
        lines.append("%-9s explore_radius=%d fight_ratio=%.2f hire_heroes=%.2f "
                     "max_targets_per_day=%d" % (
                         r, cfg["explore_radius"], cfg["fight_ratio"],
                         cfg["hire_heroes"], cfg["max_targets_per_day"]))
    lines.append("")
    lines.append("Difficulty (basic_info.difficulty -> max_ai_heroes / world_hero_cap):")
    for d in sorted(DIFFICULTY):
        c = DIFFICULTY[d]
        lines.append("  %d %-10s max_ai_heroes=%s world_hero_cap=%d "
                     "human_gold=%d ai_gold=%d" % (
                         d, c["name"], c["max_ai_heroes"] or "unlisted",
                         c["world_hero_cap"], c["human_gold"], c["ai_gold"]))
    lines.append(DIFFICULTY_NOTES)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Coarse AI-player N-day simulation from h3mtxt JSON")
    ap.add_argument("map_json", nargs="?", help="h3mtxt-exported map JSON")
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--seed", default=None)
    ap.add_argument("--difficulty", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="write full JSON here")
    ap.add_argument("--verdict", action="store_true",
                    help="print only the map verdict line")
    ap.add_argument("--describe-roles", action="store_true")
    args = ap.parse_args(argv)
    if args.describe_roles:
        print(describe_roles())
        return 0
    if not args.map_json:
        ap.error("map_json is required unless --describe-roles")
    mi = load_map(args.map_json)
    res = simulate_map(mi, days=args.days, seed=args.seed,
                       difficulty=args.difficulty)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    if args.verdict:
        v = res["verdict"]
        print("%s\t%s\tdiff=%s\tdays=%d\tstrongest_ai=%.1f" % (
            res["map"] or os.path.basename(args.map_json),
            v["map"], res["difficulty_name"], res["days"],
            v["strongest_ai_final"]))
        return 0
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print("map=%s size=%d diff=%s days=%d verdict=%s" % (
            res["map"], res["size"], res["difficulty_name"], res["days"],
            res["verdict"]["map"]))
        for color, p in res["players"].items():
            print("%-8s human=%d role=%-9s heroes=%d(hired %d) gold=%d "
                  "battles=%d wins=%d losses=%d strength=%.1f->%.1f "
                  "verdict=%s" % (
                      color, p["is_human"], p["role"] or "-",
                      p["heroes_final"], p["hired"], p["gold_final"],
                      p["battles"], p["wins"], p["hero_losses"],
                      p["peak_strength"], p["final_strength"],
                      p["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
