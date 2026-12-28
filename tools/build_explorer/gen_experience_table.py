#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_experience_table.py — 生成「资源情景 → 推荐路线」开局经验表（Markdown + TSV）。

情景：
  S1  Castle 初始资源（Normal/knight：20000 金，木/矿各 20，四魔各 10；每类矿各 1 座）
      → 最早出 Angel
  S2  Castle 木材充足（木 80）→ 最早出 Cavalier
  S3  Castle 无贵重资源（四魔 = 0）→ 射手线 Archer
  S4  9 族 generic（各自 Normal 起始资源 + 每类矿各 1 座）→ 最早出本族 7 级基础兵

产出：
  reports/2026-12-28-h3-opening-experience-table.md
  reports/2026-12-28-h3-opening-experience-table.tsv

运行：
  python3 tools/build_explorer/gen_experience_table.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import simulate as S  # noqa: E402

OUT_MD = os.path.join(REPO, "reports", "2026-12-28-h3-opening-experience-table.md")
OUT_TSV = os.path.join(REPO, "reports", "2026-12-28-h3-opening-experience-table.tsv")

FACTION_ORDER = ["castle", "rampart", "tower", "inferno", "necropolis",
                 "dungeon", "stronghold", "fortress", "conflux"]
CN = {"castle": "Castle", "rampart": "Rampart", "tower": "Tower", "inferno": "Inferno",
      "necropolis": "Necropolis", "dungeon": "Dungeon", "stronghold": "Stronghold",
      "fortress": "Fortress", "conflux": "Conflux"}

# 各族 7 级基础兵（VCMI creatures 里 level 7 且无 upgrades 的是升级形态）
LEVEL7 = {
    "castle": "angel", "rampart": "greenDragon", "tower": "giant",
    "inferno": "devil", "necropolis": "boneDragon", "dungeon": "redDragon",
    "stronghold": "behemoth", "fortress": "hydra", "conflux": "firebird",
}

MINE_ALL = {"gold": 1, "wood": 1, "ore": 1, "mercury": 1, "sulfur": 1,
            "crystal": 1, "gems": 1}


def run_case(bdata, cdata, meta, fac, target, start, mines, economy=True, max_day=120):
    buildings = bdata[fac]["buildings"]
    creatures = cdata[fac]
    dwelling = None
    for bk, be in buildings.items():
        if (be.get("produce") or {}).get("creature") == target:
            dwelling = bk
            break
    if dwelling is None:
        raise SystemExit("no dwelling for %s %s" % (fac, target))
    mine_vec = tuple(S.MINE_INCOME[r] * mines.get(r, 0) for r in S.RES)
    res = S.simulate(buildings, {dwelling: True}, start, mine_vec,
                     max_day=max_day, economy=economy)
    return dwelling, res


def route_str(res, bdata, fac):
    if not res:
        return ""
    bs = bdata[fac]["buildings"]
    parts = []
    for st in res["order"]:
        k = st["building"]
        e = bs.get(k) or {}
        nm = e.get("wiki_name") or k
        parts.append("d%d:%s" % (st["day"], nm))
    return " → ".join(parts)


def main():
    bdata, cdata, meta = S.load()
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    normal = {r: int(meta["start_resources_human_knight"].get(r, 0)) for r in S.RES}

    cases = []

    # ── Castle 三条路 ──
    cases.append({
        "scenario_id": "castle_angel_initial",
        "faction": "castle",
        "scenario": "Castle 初始资源（Normal/knight，20000 金 / 木20 / 矿20 / 四魔各10；每类矿各1座）",
        "target": "angel",
        "start": normal, "mines": MINE_ALL,
    })
    cases.append({
        "scenario_id": "castle_cavalier_woodrich",
        "faction": "castle",
        "scenario": "Castle 木材充足（木 80，其余同 Normal；每类矿各1座）",
        "target": "cavalier",
        "start": dict(normal, wood=80), "mines": MINE_ALL,
    })
    cases.append({
        "scenario_id": "castle_archer_nomagic",
        "faction": "castle",
        "scenario": "Castle 无贵重资源（金20000 / 木20 / 矿20；四魔=0；每类矿各1座）",
        "target": "archer",
        "start": dict(normal, mercury=0, sulfur=0, crystal=0, gems=0), "mines": MINE_ALL,
    })

    # ── 9 族 generic ──
    for fac in FACTION_ORDER:
        cases.append({
            "scenario_id": "%s_generic_l7" % fac,
            "faction": fac,
            "scenario": "%s 初始资源（Normal）+ 每类矿各 1 座 → 最早出 7 级基础兵" % CN[fac],
            "target": LEVEL7[fac],
            "start": normal, "mines": MINE_ALL,
        })

    rows = []
    for cs in cases:
        fac = cs["faction"]
        dwelling, res = run_case(bdata, cdata, meta, fac, cs["target"], cs["start"],
                                 cs["mines"])
        route = route_str(res, bdata, fac)
        rows.append({
            "scenario_id": cs["scenario_id"],
            "faction": CN[fac],
            "target_creature": cs["target"],
            "target_dwelling": dwelling,
            "start_gold": cs["start"]["gold"],
            "start_wood": cs["start"]["wood"],
            "start_ore": cs["start"]["ore"],
            "start_mercury": cs["start"]["mercury"],
            "start_sulfur": cs["start"]["sulfur"],
            "start_crystal": cs["start"]["crystal"],
            "start_gems": cs["start"]["gems"],
            "mines": "%d/%d/%d/%d/%d/%d/%d" % tuple(cs["mines"][r] for r in S.RES),
            "earliest_day": res["day"] if res else "",
            "buildings_count": len(res["order"]) if res else "",
            "route": route,
            "scenario": cs["scenario"],
        })
        print("%-24s %-10s %-12s day=%-3s %s" % (cs["scenario_id"], CN[fac], cs["target"],
                                                 res["day"] if res else "NONE",
                                                 route[:120]))

    cols = ["scenario_id", "faction", "target_creature", "target_dwelling",
            "start_gold", "start_wood", "start_ore", "start_mercury",
            "start_sulfur", "start_crystal", "start_gems", "mines",
            "earliest_day", "buildings_count", "route", "scenario"]
    with open(OUT_TSV, "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")) for c in cols) + "\n")

    md = []
    md.append("# H3 开局经验表：资源情景 → 推荐路线（Build Explorer v1）")
    md.append("")
    md.append("生成：`python3 tools/build_explorer/gen_experience_table.py` · "
              "数据：`tools/build_explorer/data/h3_buildings.json` + `h3_creatures.json` · "
              "模拟器：`tools/build_explorer/simulate.py`")
    md.append("")
    md.append("**口径**：每日建造上限 1 座（VCMI `gameConfig.json` "
              "`settings.towns.buildingsPerTurnCap = 1`）；第 1 天只有起始资源，"
              "第 2 天起每天开头先收日收入（大厅/资源塔 + 矿场）再建；"
              "起始资源取自 VCMI `difficulty.json` 的 `human.knight`（Normal：金 20000，"
              "木/矿各 20，水银/硫磺/水晶/宝石各 10）；矿场日收入取自 wiki `Mine` 页"
              "（金 1000、木 2、矿 2、四魔各 1）。")
    md.append("")
    md.append("## 一、Castle 三条路（验收情景）")
    md.append("")
    md.append("| # | 情景 | 目标兵种 | 最早天数 | 建造序列 |")
    md.append("|---|---|---|---|---|")
    for r in rows[:3]:
        md.append("| %s | %s | %s | **第 %s 天** | %s |" % (
            r["scenario_id"], r["scenario"], r["target_creature"],
            r["earliest_day"], r["route"]))
    md.append("")
    md.append("## 二、9 族 generic（初始资源 + 每类矿各 1 座 → 7 级基础兵）")
    md.append("")
    md.append("| 族 | 目标 7 级兵 | 最早天数 | 建造数 | 建造序列 |")
    md.append("|---|---|---|---|---|")
    for r in rows[3:]:
        md.append("| %s | %s | **第 %s 天** | %s | %s |" % (
            r["faction"], r["target_creature"], r["earliest_day"],
            r["buildings_count"], r["route"]))
    md.append("")
    md.append("## 三、TSV")
    md.append("")
    md.append("`reports/2026-12-28-h3-opening-experience-table.tsv`（列：%s）" % ", ".join(cols))
    md.append("")
    md.append("## 四、诚实边界")
    md.append("")
    md.append("- 只建模「建筑 + 资源」：不含英雄拾取、事件、宝物、市场换资源、"
              "招募花销（出 7 级兵『可建』≠ 买得起兵）。")
    md.append("- 每类矿各 1 座是理想化假设（真实地图不保证开局有全部 7 类矿）。")
    md.append("- 每日 1 座上限按 VCMI 默认；部分 H3 规则/Town 特例（如 Capitol 全图唯一）"
              "未建模。")
    md.append("- 特殊建筑（如 Castle 的 Stables、Tower 的 Library）进了前提链时才建模；"
              "其余特色建筑未纳入经济搜索。")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("wrote", OUT_MD)
    print("wrote", OUT_TSV)
    return 0


if __name__ == "__main__":
    sys.exit(main())
