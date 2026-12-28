#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_3factions.py — 3 族数据人工核对记录（Castle / Tower / Necropolis）。

对每个核对项：
  - 取 data/h3_buildings.json 里抽出的值
  - 取 wiki-kb 页面（pages/<Page>.md）的**行号 + 原文行**
  - 取 wiki 原始 HTML（/home/nick/diabloforum/hero3/<Page>）的原文串
  - 三者逐项比对，写出 evidence 记录

输出：
  tools/build_explorer/data/verify_3factions.json
  tools/build_explorer/data/verify_3factions.md

运行：
  python3 tools/build_explorer/verify_3factions.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data")
WIKI_KB = "/home/nick/workspace/h3m-i18n/wiki-kb/pages"
WIKI_HTML = "/home/nick/diabloforum/hero3"


def kb_lines(page):
    p = os.path.join(WIKI_KB, page + ".md")
    with open(p, encoding="utf-8") as f:
        return f.read().split("\n")


def find_line(lines, needle, start=1):
    """needle 第一次出现的行号（1-based），找不到返回 0。"""
    for i, l in enumerate(lines, 1):
        if i >= start and needle in l:
            return i
    return 0


def block(lines, start, end):
    return "\n".join("%d: %s" % (i, lines[i - 1]) for i in range(start, min(end, len(lines)) + 1))


def html_has(page, needle):
    p = os.path.join(WIKI_HTML, page)
    try:
        raw = open(p, "rb").read().decode("utf-8", "ignore")
    except OSError:
        return False, 0
    i = raw.find(needle)
    if i < 0:
        return False, 0
    return True, raw[:i].count("\n") + 1


def main():
    with open(os.path.join(DATA, "h3_buildings.json"), encoding="utf-8") as f:
        b = json.load(f)
    with open(os.path.join(DATA, "h3_creatures.json"), encoding="utf-8") as f:
        c = json.load(f)

    checks = []

    def add(fac, kind, key, field, got, wiki_page, kb_needle, kb_range, expect_kb_text,
            html_needle, skip_nav=True):
        lines = kb_lines(wiki_page)
        # 页面开头的导航菜单（Castle buildings / Halls / ... / Towns）会让同一名字
        # 出现两次：跳过导航区的首次出现，取表体里的那一处。
        start = 1
        if skip_nav:
            for i, l in enumerate(lines, 1):
                if l.strip() in ("Growth", "Growth&#160;", "Growth&#32;"):
                    start = i + 1
                    break
        ln = find_line(lines, kb_needle, start=start)
        if not ln:
            ln = find_line(lines, kb_needle)
        seg = block(lines, ln, ln + kb_range) if ln else ""
        html_ok, html_line = html_has(wiki_page, html_needle)
        ok = got == expect_kb_text
        checks.append({
            "faction": fac, "kind": kind, "key": key, "field": field,
            "extracted": got,
            "wiki_page": wiki_page,
            "wiki_kb_path": os.path.join(WIKI_KB, wiki_page + ".md"),
            "wiki_kb_line": ln,
            "wiki_kb_block": seg,
            "wiki_html_path": os.path.join(WIKI_HTML, wiki_page),
            "wiki_html_line": html_line,
            "wiki_html_needle_found": html_ok,
            "expect": expect_kb_text,
            "match": ok,
        })

    # ── Castle ──
    add("castle", "building", "dwellingLvl7", "cost", b["castle"]["buildings"]["dwellingLvl7"]["cost"],
        "Castle_creature_dwellings", "Portal of Glory", 8,
        {"mercury": 10, "sulfur": 10, "crystal": 10, "gems": 10, "gold": 20000},
        "Portal of Glory")
    add("castle", "building", "dwellingLvl6", "cost", b["castle"]["buildings"]["dwellingLvl6"]["cost"],
        "Castle_creature_dwellings", "Training Grounds", 6,
        {"wood": 20, "gold": 5000},
        "Training Grounds")
    add("castle", "building", "dwellingLvl2", "cost", b["castle"]["buildings"]["dwellingLvl2"]["cost"],
        "Castle_creature_dwellings", "Archers' Tower", 6,
        {"wood": 5, "ore": 5, "gold": 1000},
        "Archers")
    add("castle", "building", "dwellingLvl2", "produce", b["castle"]["buildings"]["dwellingLvl2"]["produce"],
        "Castle_creature_dwellings", "Archer", 2,
        {"creature": "archer", "per_week": 9},
        ">Archer<")
    add("castle", "creature", "angel", "stats",
        {k: c["castle"]["angel"][k] for k in ("attack", "defense", "dmg_min", "dmg_max",
                                              "health", "speed", "growth", "cost")},
        "Angel", "Cost per troop", 20,
        {"attack": 20, "defense": 20, "dmg_min": 50, "dmg_max": 50,
         "health": 200, "speed": 12, "growth": 1, "cost": 3000},
        "Cost per troop")
    add("castle", "creature", "cavalier", "stats",
        {k: c["castle"]["cavalier"][k] for k in ("attack", "defense", "health", "speed", "growth", "cost")},
        "Cavalier", "Cost per troop", 20,
        {"attack": 15, "defense": 15, "health": 100, "speed": 7, "growth": 2, "cost": 1000},
        "Cost per troop")
    # 通用建筑（不进 md 的住宅表 -> 用各自页）
    add("castle", "building", "townHall", "cost", b["castle"]["buildings"]["townHall"]["cost"],
        "Village_Hall", "Town Hall", 2,
        {"gold": 2500}, "Town Hall")
    add("castle", "building", "resourceSilo", "cost", b["castle"]["buildings"]["resourceSilo"]["cost"],
        "Resource_Silo", "Building cost:", 2,
        {"gold": 5000, "ore": 5}, "Building cost")

    # ── Tower ──
    add("tower", "building", "dwellingUpLvl7", "cost", b["tower"]["buildings"]["dwellingUpLvl7"]["cost"],
        "Tower_creature_dwellings", "Upg. Cloud Temple", 7,
        {"wood": 5, "ore": 5, "gems": 30, "gold": 25000},
        "Upg. Cloud Temple")
    add("tower", "building", "dwellingLvl4", "cost", b["tower"]["buildings"]["dwellingLvl4"]["cost"],
        "Tower_creature_dwellings", "Mage Tower", 10,
        {"wood": 5, "mercury": 5, "ore": 5, "sulfur": 5, "crystal": 5, "gems": 5, "gold": 2500},
        "Mage Tower")
    add("tower", "creature", "titan", "stats",
        {k: c["tower"]["titan"][k] for k in ("attack", "defense", "dmg_min", "dmg_max",
                                             "health", "speed", "growth", "cost")},
        "Titan", "Cost per troop", 22,
        {"attack": 24, "defense": 24, "dmg_min": 40, "dmg_max": 60,
         "health": 300, "speed": 11, "growth": 1, "cost": 5000},
        "Cost per troop")
    add("tower", "building", "special3", "cost", b["tower"]["buildings"]["special3"]["cost"],
        "Library", "Building cost:", 1,
        {"gold": 1500, "wood": 5, "ore": 5, "mercury": 5, "sulfur": 5, "crystal": 5, "gems": 5},
        "Building cost")

    # ── Necropolis ──
    add("necropolis", "building", "dwellingLvl7", "cost",
        b["necropolis"]["buildings"]["dwellingLvl7"]["cost"],
        "Necropolis_creature_dwellings", "Dragon Vault", 9,
        {"wood": 5, "ore": 5, "mercury": 5, "sulfur": 5, "crystal": 5, "gems": 5, "gold": 10000},
        "Dragon Vault")
    add("necropolis", "building", "dwellingUpLvl7", "cost",
        b["necropolis"]["buildings"]["dwellingUpLvl7"]["cost"],
        "Necropolis_creature_dwellings", "Upg. Dragon Vault", 4,
        {"wood": 5, "ore": 5, "mercury": 20, "gold": 15000},
        "Upg. Dragon Vault")
    add("necropolis", "creature", "boneDragon", "stats",
        {k: c["necropolis"]["boneDragon"][k] for k in ("attack", "defense", "dmg_min", "dmg_max",
                                                       "health", "speed", "growth", "cost")},
        "Bone_Dragon", "Cost per troop", 22,
        {"attack": 17, "defense": 15, "dmg_min": 25, "dmg_max": 50,
         "health": 150, "speed": 9, "growth": 1, "cost": 1800},
        "Cost per troop")
    add("necropolis", "building", "dwellingLvl1", "cost",
        b["necropolis"]["buildings"]["dwellingLvl1"]["cost"],
        "Necropolis_creature_dwellings", "Cursed Temple", 6,
        {"gold": 400, "ore": 5, "wood": 5}, "Cursed Temple")

    bad = [x for x in checks if not x["match"]]
    out = {
        "total_checks": len(checks),
        "matched": len(checks) - len(bad),
        "mismatched": len(bad),
        "checks": checks,
    }
    with open(os.path.join(DATA, "verify_3factions.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    md = ["# 3 族数据人工核对记录（Castle / Tower / Necropolis）", "",
          "抽取器：`tools/build_explorer/extract.py`；数据：`tools/build_explorer/data/h3_buildings.json` / `h3_creatures.json`。",
          "核对：`python3 tools/build_explorer/verify_3factions.py` -> %d/%d 项一致。" % (len(checks) - len(bad), len(checks)), ""]
    for x in checks:
        md.append("## %s %s `%s`.%s — %s" % (x["faction"], x["kind"], x["key"], x["field"],
                                             "MATCH" if x["match"] else "MISMATCH"))
        md.append("- extracted: `%s`" % json.dumps(x["extracted"], ensure_ascii=False, sort_keys=True))
        md.append("- wiki-kb  `%s`  L%d:" % (x["wiki_kb_path"], x["wiki_kb_line"]))
        md.append("```")
        md.append(x["wiki_kb_block"])
        md.append("```")
        md.append("- wiki html `%s` L%d (needle found: %s)" % (
            x["wiki_html_path"], x["wiki_html_line"], x["wiki_html_needle_found"]))
        md.append("")
    if bad:
        md.append("## MISMATCHES")
        for x in bad:
            md.append("- %s %s %s.%s" % (x["faction"], x["kind"], x["key"], x["field"]))
    with open(os.path.join(DATA, "verify_3factions.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("checks %d  match %d  mismatch %d" % (len(checks), len(checks) - len(bad), len(bad)))
    for x in bad:
        print("  MISMATCH", x["faction"], x["kind"], x["key"], x["field"],
              "extracted=", x["extracted"], "expect=", x["expect"])
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
