#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""simulate.py — Build Explorer：H3 开局「最早出某兵种」建造序列与天数。

模型（全部来自本仓 data/ 里的实测数据，口径写在 docstring 末尾）：
  * 起始资源   --difficulty knight|pawn|rook|queen|king（VCMI difficulty.json
               的 human.*，knight=Normal: 20000 金 / 木 20 / 矿 20 / 四魔 10）
               或 --resources "gold=20000,wood=20,ore=20,..." 直接给
  * 每日收入   = 已建的金币建筑（Village/Town/City Hall、Capitol、Resource Silo、
                矿场 --mines 计数）+ 每类矿场的固定日收（Mine 页）
               --mines "gold=1,wood=1,ore=1,mercury=0,sulfur=0,crystal=0,gems=0"
               表示开局已占有的矿场数
  * 每日建造上限 = 1 座（VCMI gameConfig.json towns.buildingsPerTurnCap = 1）
  * 第 1 天：起始资源，无收入；第 2 天起每天开头先收日收入，再建 1 座
  * 前提：二进制的 requires（allOf 已展开）+ upgrades（升级建筑要先有被升级的建筑）
  * 目标：把「生产某兵种的住宅」建成的当天，即「最早出该兵种的天数」

算法：按天 BFS + 每状态资源 Pareto 剪枝（同 braver」建成集合下，更晚且资源不更多
的状态被丢弃）。可建集合 = 目标前提闭包 ∪ 经济建筑（产资源的建筑 + 它们的
前提），所以模型会正确地「先升 Town Hall 再攒钱」这类经济选择也纳进来。

用法：
  python3 tools/build_explorer/simulate.py --faction castle --target angel
  python3 tools/build_explorer/simulate.py --faction castle --target champion \
      --resources "gold=20000,wood=60,ore=20,mercury=10,sulfur=10,crystal=10,gems=10"
  python3 tools/build_explorer/simulate.py --faction castle --target archer --no-economy
  python3 tools/build_explorer/simulate.py --faction castle --list-targets
  python3 tools/build_explorer/simulate.py --faction castle --target angel --json
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

RES = ["wood", "ore", "mercury", "sulfur", "crystal", "gems", "gold"]

# 矿场日收入（wiki Mine 页，数据见 data/extract_meta.json 的 mine_income_wiki_text）
MINE_INCOME = {"wood": 2, "ore": 2, "mercury": 1, "sulfur": 1,
               "crystal": 1, "gems": 1, "gold": 1000}

HALL_CHAIN = ["villageHall", "townHall", "cityHall", "capitol"]

ECONOMY_SEEDS = ["townHall", "cityHall", "capitol", "marketplace",
                 "resourceSilo", "tavern"]


def load():
    with open(os.path.join(DATA, "h3_buildings.json"), encoding="utf-8") as f:
        b = json.load(f)
    with open(os.path.join(DATA, "h3_creatures.json"), encoding="utf-8") as f:
        c = json.load(f)
    with open(os.path.join(DATA, "extract_meta.json"), encoding="utf-8") as f:
        m = json.load(f)
    return b, c, m


def vec(d, default=0):
    return tuple(int(d.get(r, default)) for r in RES)


def add_vec(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub_vec(a, b):
    return tuple(x - y for x, y in zip(a, b))


def leq_vec(a, b):
    return all(x <= y for x, y in zip(a, b))


def dominates(p1, p2):
    """p1 支配 p2：p1 的天数更早（或相同）且资源逐项不少于 p2。"""
    d1, r1 = p1
    d2, r2 = p2
    return d1 <= d2 and leq_vec(r2, r1)


def closure(buildings, seeds):
    """seeds 的（二进制）前提闭包。"""
    seen = set()
    stack = list(seeds)
    while stack:
        k = stack.pop()
        if k in seen or k not in buildings:
            continue
        seen.add(k)
        for r in buildings[k].get("requires") or []:
            if r not in seen:
                stack.append(r)
    return seen


def economy_closure(buildings, cap=8):
    """产资源/金币的经济建筑及其前提（作为可选建造集合）。"""
    seeds = [k for k in ECONOMY_SEEDS if k in buildings]
    # 也把任何 produce 里有资源的建筑纳入（例如 grail 不算，需 grail 模式的不管）
    for k, e in buildings.items():
        p = e.get("produce") or {}
        if any(r in p for r in RES) and not k.startswith("grail"):
            if k not in seeds:
                seeds.append(k)
    return closure(buildings, seeds)


def daily_income(built, buildings, mine_vec, extra_income):
    """某天开始时的日收入 = 最高等级大厅的金币收入 + 其他产资源建筑 + 矿场。"""
    inc = list(mine_vec)
    hall_gold = 0
    for k in HALL_CHAIN:
        if k in built:
            p = (buildings.get(k) or {}).get("produce") or {}
            if p.get("gold"):
                hall_gold = max(hall_gold, int(p["gold"]))
    inc[RES.index("gold")] += hall_gold
    for k in built:
        if k in HALL_CHAIN:
            continue
        p = (buildings.get(k) or {}).get("produce") or {}
        for r in RES:
            if r in p and isinstance(p[r], (int, float)):
                inc[RES.index(r)] += int(p[r])
    for r, v in (extra_income or {}).items():
        if r in RES:
            inc[RES.index(r)] += int(v)
    return tuple(inc)


def simulate(buildings, target_cost_map, start_res, mine_vec, max_day=120,
             economy=True, extra_income=None, strict_affordable=True):
    """按天 BFS 求最早建成集合（把 target 的所有 key 都要建成）。

    target: set of building keys that must all be built (通常是单个住宅 key)。
    返回: {"day": int, "order": [ {day, building, cost, resources_after} ]}
          或 None（max_day 内不可达）
    """
    target = set(target_cost_map)
    allowed = set(closure(buildings, target))
    if economy:
        allowed |= economy_closure(buildings)
    allowed &= set(buildings)

    def cost_of(k):
        return vec(buildings[k].get("cost") or {})

    # villageHall 是开局自动存在（wiki: "Automatically part of all towns; provides
    # an income of 500 per day"），不占建造日
    built0 = frozenset(["villageHall"] if "villageHall" in buildings else [])
    res0 = vec(start_res)

    # frontier: dict built_frozenset -> list of (res_tuple, path)  (Pareto 前沿)
    frontier = {built0: [(res0, [])]}
    if target <= set(built0):
        return {"day": 0, "order": []}

    for day in range(1, max_day + 1):
        next_frontier = {}
        hits = []
        for st, plains in frontier.items():
            inc_st = daily_income(st, buildings, mine_vec, extra_income)
            for res, path in plains:
                # 当天收入（第 1 天也有矿场/自动收入的吗？口径：第 1 天给起始资源，
                # 矿场收入从第 2 天起算 -> 见 docstring
                r = add_vec(res, inc_st) if day > 1 else res
                # 选项 A：今天不建
                cands = [(st, r, path)]
                # 选项 B：今天建一座可建的
                for k in sorted(allowed):
                    if k in st:
                        continue
                    e = buildings[k]
                    ok = True
                    for req in e.get("requires") or []:
                        if req not in st:
                            ok = False
                            break
                    if not ok:
                        continue
                    c = cost_of(k)
                    if not leq_vec(c, r):
                        continue
                    rest = sub_vec(r, c)
                    new_st = frozenset(set(st) | {k})
                    cands.append((new_st, rest, path + [{
                        "day": day, "building": k, "cost": dict(zip(RES, c)),
                        "resources_after": dict(zip(RES, rest)),
                    }]))
                for new_st, rest, new_path in cands:
                    if target <= set(new_st):
                        hits.append((sum(rest), rest, new_path))
                        continue
                    lst = next_frontier.setdefault(new_st, [])
                    # Pareto 剪枝
                    dominated = False
                    for i, (r2, p2) in enumerate(lst):
                        if leq_vec(rest, r2):
                            dominated = True
                            break
                    if dominated:
                        continue
                    lst = [(r2, p2) for (r2, p2) in lst if not leq_vec(r2, rest)]
                    lst.append((rest, new_path))
                    next_frontier[new_st] = lst
        if hits:
            # 同一天达成目标的候选路径：优先「步骤最少」（最直接的推荐路线），
            # 其次余量最大（同样的步数下，攒得更多的）
            hits.sort(key=lambda h: (len(h[2]), -h[0]))
            _sum, rest, path = hits[0]
            return {"day": day, "order": path,
                    "resources_after": dict(zip(RES, rest)),
                    "candidate_paths": len(hits),
                    "idle_days": day - len(path)}
        frontier = next_frontier
        if not frontier:
            break
    return None


def parse_kv(s, keys=None):
    out = {}
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        k, _, v = part.partition("=")
        k = k.strip()
        if keys and k not in keys:
            raise SystemExit("unknown key %r (valid: %s)" % (k, ", ".join(keys)))
        out[k] = int(v)
    return out


def main():
    ap = argparse.ArgumentParser(description="H3 Build Explorer (earliest dwelling simulator)")
    ap.add_argument("--faction", default="castle", choices=["castle", "rampart", "tower",
                    "inferno", "necropolis", "dungeon", "stronghold", "fortress", "conflux"])
    ap.add_argument("--target", help="creature key (e.g. angel, champion, archer) "
                                     "or building key (dwellingLvl7)")
    ap.add_argument("--difficulty", default="knight",
                    choices=["pawn", "knight", "rook", "queen", "king"],
                    help="VCMI difficulty.json human.* starting resources (default knight=Normal)")
    ap.add_argument("--resources", help="override start resources: gold=20000,wood=20,...")
    ap.add_argument("--mines", default="gold=1,wood=1,ore=1,mercury=1,sulfur=1,crystal=1,gems=1",
                    help="owned mines: gold=1,wood=1,ore=1,mercury=1,... "
                         "(default: one of each of the 7 mine types)")
    ap.add_argument("--extra-income", default="",
                    help="additional per-day income: gold=500 (e.g. hero Estates)")
    ap.add_argument("--max-day", type=int, default=120)
    ap.add_argument("--no-economy", action="store_true",
                    help="do not consider optional economy buildings (only the prerequisite closure)")
    ap.add_argument("--list-targets", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    bdata, cdata, meta = load()
    fac = args.faction
    buildings = bdata[fac]["buildings"]
    creatures = cdata[fac]

    if args.list_targets:
        for k, c in sorted(creatures.items(), key=lambda kv: (kv[1]["level"], kv[1]["id"])):
            if k in buildings.get("__never__", {}):
                pass
            print("%-22s id=%-3d level=%d %s" % (k, c["id"], c["level"], c["name"]))
        return 0

    if not args.target:
        raise SystemExit("--target is required (or --list-targets)")

    tgt = args.target
    if tgt in creatures:
        # 兵种 key -> 它的住宅
        dwelling = None
        for bk, be in buildings.items():
            if (be.get("produce") or {}).get("creature") == tgt:
                dwelling = bk
                break
        if dwelling is None:
            raise SystemExit("no dwelling produces creature %r" % tgt)
    elif tgt in buildings:
        dwelling = tgt
    else:
        raise SystemExit("unknown target %r: not a creature key nor a building key" % tgt)

    if args.resources:
        start = parse_kv(args.resources, RES)
    else:
        start = meta["start_resources_human_knight"] if args.difficulty == "knight" else None
        if start is None:
            with open("/home/nick/workspace/vcmi-install/share/vcmi/config/difficulty.json",
                      encoding="utf-8") as f:
                import re
                txt = f.read()
            txt = re.sub(r"//[^\n]*", "", txt)
            txt = re.sub(r",(\s*[}\]])", r"\1", txt)
            diff = json.loads(txt)
            start = diff["human"][args.difficulty]["resources"]
    mine_counts = parse_kv(args.mines, RES) if args.mines else {}
    mine_vec = tuple(MINE_INCOME[r] * mine_counts.get(r, 0) for r in RES)
    extra_income = parse_kv(args.extra_income, RES) if args.extra_income else {}

    res = simulate(buildings, {dwelling: True}, start, mine_vec,
                   max_day=args.max_day, economy=not args.no_economy,
                   extra_income=extra_income)

    out = {
        "faction": fac,
        "target": tgt,
        "dwelling": dwelling,
        "difficulty": args.difficulty if not args.resources else "custom",
        "start_resources": {r: int(start.get(r, 0)) for r in RES},
        "mine_counts": mine_counts,
        "mine_income_per_day": dict(zip(RES, mine_vec)),
        "buildings_per_day": 1,
        "result": res,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0

    print("faction=%s target=%s dwelling=%s" % (fac, tgt, dwelling))
    print("start: " + " ".join("%s=%d" % (r, int(start.get(r, 0))) for r in RES))
    print("mines: " + " ".join("%s=%d" % (r, mine_counts.get(r, 0)) for r in RES)
          + "  -> /day " + " ".join("%s=%d" % (r, v) for r, v in zip(RES, mine_vec)))
    if res is None:
        print("UNREACHABLE within %d days" % args.max_day)
        return 1
    print("EARLIEST DAY: %d   (%d buildings, 1/day cap)" % (res["day"], len(res["order"])))
    for step in res["order"]:
        c = " ".join("%s=%d" % (k, v) for k, v in step["cost"].items() if v)
        print("  day %2d  %-16s  cost[%s]" % (step["day"], step["building"], c))
    ra = res.get("resources_after") or {}
    print("  left after build: " + " ".join("%s=%d" % (r, ra.get(r, 0)) for r in RES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
