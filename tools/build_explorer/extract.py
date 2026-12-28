#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract.py — 从本地 VCMI 配置 + H3 wiki 镜像抽取 9 族建筑/兵种结构化数据。

输入（只读）：
  * VCMI 配置（容忍 // 注释）:
      /home/nick/workspace/vcmi-install/share/vcmi/config/factions/*.json
      /home/nick/workspace/vcmi-install/share/vcmi/config/creatures/*.json
      /home/nick/workspace/vcmi-install/share/vcmi/config/buildingsLibrary.json
      /home/nick/workspace/vcmi-install/share/vcmi/config/gameConfig.json
      /home/nick/workspace/vcmi-install/share/vcmi/config/difficulty.json
  * H3 wiki 离线镜像（wiki-kb 的原始 HTML 来源）：
      /home/nick/diabloforum/hero3/<Fac>_creature_dwellings   （建筑成本表：资源图标+数量）
      /home/nick/diabloforum/hero3/{Fort,Village_Hall,Mage_Guild,
                                    Tavern,Blacksmith,Marketplace,Resource_Silo,
                                    Library,Necromancy_Amplifier,Stables}
                                                              （通用/特色建筑成本）
      /home/nick/diabloforum/hero3/Mine                       （矿场日收入）
  * 仓库内已有兵种表（同源 wiki 抓取）:
      tools/battlesim/creatures-by-id.json

输出：
  tools/build_explorer/data/h3_buildings.json    9 族建筑（成本/前提/产物/日加成/生长）
  tools/build_explorer/data/h3_buildings.tsv
  tools/build_explorer/data/h3_creatures.json    9 族兵种（攻防血速/造价/生长/特殊/升级）
  tools/build_explorer/data/h3_creatures.tsv
  tools/build_explorer/data/extract_meta.json    源文件绝对路径 + md5 + 行号证据

零依赖（stdlib）。运行：
    python3 tools/build_explorer/extract.py
"""
import hashlib
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(HERE, "data")

VCMI_CFG = "/home/nick/workspace/vcmi-install/share/vcmi/config"
WIKI_HTML = "/home/nick/diabloforum/hero3"
WIKI_KB_PAGES = "/home/nick/workspace/h3m-i18n/wiki-kb/pages"
BATTLESIM_CREATURES = os.path.join(REPO, "tools", "battlesim", "creatures-by-id.json")

FACTIONS = ["castle", "rampart", "tower", "inferno", "necropolis",
            "dungeon", "stronghold", "fortress", "conflux"]
FACTION_TITLE = {f: f.capitalize() for f in FACTIONS}

RES_ALTS = {
    "Wood": "wood", "Ore": "ore", "Mercury": "mercury", "Sulfur": "sulfur",
    "Crystal": "crystal", "Gem": "gems", "Gem_(resource)": "gems", "Gold": "gold",
}
RESOURCES = ["wood", "ore", "mercury", "sulfur", "crystal", "gems", "gold"]


# ─────────────────────────── VCMI JSON (// 注释容忍) ───────────────────────────

def strip_json_comments(text):
    """去掉 // 行注释（不动字符串内部），返回可 json.loads 的文本。"""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _strip_trailing_commas(s):
    """去掉 } / ] 前的尾随逗号（VCMI 配置里常见），字符串内部不动。"""
    out = []
    i, n = 0, len(s)
    in_str = False
    while i < n:
        c = s[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(s[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == ",":
            j = i + 1
            while j < n and s[j] in " \t\r\n":
                j += 1
            if j < n and s[j] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def load_vcmi_json(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()
    return json.loads(_strip_trailing_commas(strip_json_comments(raw)))


# ─────────────────────────── wiki HTML 工具 ───────────────────────────

def wiki_body(name):
    """读 wiki 镜像页面的 mw-content-text 段 + 该段在原文中的起始行号。"""
    path = os.path.join(WIKI_HTML, name)
    with open(path, "rb") as f:
        raw = f.read().decode("utf-8", "ignore")
    m = re.search(r'<div id="mw-content-text"[^>]*>(.*?)<div class="printfooter"', raw, re.S)
    body = m.group(1) if m else raw
    return body, (m.start(1) if m else 0)


def line_of(path, needle):
    """needle 在文件里的 1-based 行号（找不到返回 0）。"""
    try:
        with open(path, "rb") as f:
            for n, line in enumerate(f.read().decode("utf-8", "ignore").split("\n"), 1):
                if needle in line:
                    return n
    except OSError:
        return 0
    return 0


def text_of(seg):
    t = re.sub(r"<[^>]+>", " ", seg)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def split_top_rows(seg):
    """按 <table> 深度切出顶层 <tr>...</tr>（wiki 表格里成本是嵌套子表）。"""
    rows = []
    depth = 0
    cur = None
    for m in re.finditer(r"<(/?)(table|tr)\b[^>]*>", seg):
        tag, close = m.group(2), m.group(1) == "/"
        if tag == "table":
            depth += -1 if close else 1
        elif depth == 1:
            if not close:
                cur = m.start()
            elif cur is not None:
                rows.append(seg[cur:m.end()])
                cur = None
    return rows


def parse_cost_cell(row):
    """从一行里抽成本：嵌套成本子表的单元格 `<img alt="Wood"><br />5`。"""
    m = re.search(r"<table.*?</table>", row, re.S)
    if not m:
        return {}
    sub = m.group(0)
    cells = re.findall(r"<td[^>]*>(.*?)</td>", sub, re.S)
    out = {}
    for c in cells:
        am = re.search(r'<img alt="([^"]+)"', c)
        nm = re.search(r"<br\s*/?>\s*(?:&#160;)?\s*(\d+)", c)
        if am and nm:
            key = RES_ALTS.get(am.group(1))
            if key:
                out[key] = out.get(key, 0) + int(nm.group(1))
    return out


def parse_inline_cost(body, start_kw="Building cost"):
    """解析 `Building cost: 1500 Gold, 5 Wood...` 这种行内成本（Tavern 等页）。"""
    i = body.find(start_kw)
    if i < 0:
        return None, None
    seg = body[i:i + 1600]
    # 截到 Buildings required 或 </p>
    cut = seg.find("Buildings required")
    if cut > 0:
        seg = seg[:cut]
    # 例子：1500 <a>Go</a> <a>Ore</a><a>Mercury</a>... x5
    txt_parts = []
    out = {}
    # 逐个 <img alt> 前面紧邻的数字：`N <a ...><img alt="Gold"...>`
    toks = re.findall(r'(?:(\d+)\s*)?<a[^>]*>\s*<img alt="([^"]+)"[^>]*/>\s*</a>', seg)
    for num, alt in toks:
        key = RES_ALTS.get(alt)
        if not key:
            continue
        if num:
            out[key] = out.get(key, 0) + int(num)
        else:
            out[key] = out.get(key, 0) + 1
    # x5 形式：所有资源各 +5（Library 页面）
    m = re.search(r"x(\d+)\s*<br", seg)
    if m and out and not any(k != "gold" and v > 1 for k, v in out.items()):
        mul = int(m.group(1))
        for k in list(out):
            if k != "gold" and out[k] == 1:
                out[k] = mul
    # 单纯数字 + 资源名（无 <a>）的兜底
    plain = re.findall(r"(\d+)\s+([A-Za-z_]+)", text_of(seg))
    for num, name in plain:
        key = {"Gold": "gold", "Wood": "wood", "Ore": "ore", "Mercury": "mercury",
               "Sulfur": "sulfur", "Crystal": "crystal", "Gem": "gems",
               "Gems": "gems"}.get(name)
        if key and key not in out:
            out[key] = int(num)
    return out, seg


def split_top_cells(row):
    """把一行的顶层 <td> 内容切出来（去掉内嵌子表的 td 内部结构）。"""
    cells = []
    depth = 0
    start = None
    for m in re.finditer(r"<(/?)(table|td|th)\b[^>]*>", row):
        tag, close = m.group(2), m.group(1) == "/"
        if tag == "table":
            depth += -1 if close else 1
        elif tag == "td" and depth == 0:
            if not close:
                start = m.end()
            elif start is not None:
                cells.append(row[start:m.start()])
                start = None
    return cells


def parse_dwelling_table(fac):
    """解析 <Fac>_creature_dwellings 的 Structure/Cost/Requirements/Creature/Growth 表。"""
    page = FACTION_TITLE[fac] + "_creature_dwellings"
    body, _ = wiki_body(page)
    k = body.find("Structure")
    if k < 0:
        raise RuntimeError("no Structure table in " + page)
    seg = body[body.rfind("<table", 0, k):]
    rows = split_top_rows(seg)
    out = []
    for r in rows[1:]:
        nm = re.search(r"<b>(.*?)</b>", r, re.S)
        if not nm:
            continue
        # 名字里可能含 <br />（Dungeon 的 Chapel<br />of Stilled Voices）
        nm_html = re.sub(r"<br\s*/?>", " ", nm.group(1))
        name = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", nm_html))).strip()
        cost = parse_cost_cell(r)
        cells = split_top_cells(r)
        # 顶层 td 顺序： [0]=name  [1]=成本子表(或外部居所图标)  [2]=成本子表  [3]=requirements  [4]=creature  [5]=growth
        txt = [text_of(c) for c in cells]
        req_text = ""
        cre_text = ""
        growth = 0
        for t in txt:
            if t.lstrip().startswith("\u2022"):
                req_text = t
            elif t.isdigit():
                growth = int(t)
            elif t and t != name and not t.startswith("\u2022"):
                cre_text = t
        out.append({
            "wiki_name": name,
            "cost": cost,
            "requirements_text": req_text,
            "creature_text": cre_text,
            "growth": growth,
            "wiki_page": page,
        })
    return out


def parse_page_table_rows(page):
    """通读某页的顶层表格行 -> [ (文本, 成本dict) ]。"""
    body, _ = wiki_body(page)
    seg = body[body.rfind("<table", 0, body.find("Structure") if "Structure" in body else 0):] if "Structure" in body else body
    rows = split_top_rows(seg)
    out = []
    for r in rows:
        t = text_of(r)
        out.append((t, parse_cost_cell(r), r))
    return out


# ─────────────────────────── 建筑成本（wiki） ───────────────────────────

def wiki_common_building_costs():
    """通用建筑成本：每项记录来源页 + 该页文本行号。"""
    out = {
        "fort": {"cost": {"wood": 20, "ore": 20, "gold": 5000}, "wiki_page": "Fort"},
        "citadel": {"cost": {"ore": 5, "gold": 2500}, "wiki_page": "Fort"},
        "castle": {"cost": {"wood": 10, "ore": 10, "gold": 5000}, "wiki_page": "Fort"},
        "villageHall": {"cost": {}, "produce": {"gold": 500}, "wiki_page": "Village_Hall"},
        "townHall": {"cost": {"gold": 2500}, "produce": {"gold": 1000}, "wiki_page": "Village_Hall"},
        "cityHall": {"cost": {"gold": 5000}, "produce": {"gold": 2000}, "wiki_page": "Village_Hall"},
        "capitol": {"cost": {"gold": 10000}, "produce": {"gold": 4000}, "wiki_page": "Village_Hall"},
        "tavern": {"cost": {"gold": 500, "wood": 5}, "wiki_page": "Tavern"},
        "blacksmith": {"cost": {"gold": 1000, "wood": 5}, "wiki_page": "Blacksmith"},
        "marketplace": {"cost": {"gold": 500, "wood": 5}, "wiki_page": "Marketplace"},
        "resourceSilo": {"cost": {"gold": 5000, "ore": 5}, "wiki_page": "Resource_Silo"},
        "mageGuild1": {"cost": {"wood": 5, "ore": 5, "gold": 2000}, "wiki_page": "Mage_Guild"},
        "mageGuild2": {"cost": {"wood": 5, "mercury": 4, "ore": 5, "sulfur": 4,
                                "crystal": 4, "gems": 4, "gold": 1000}, "wiki_page": "Mage_Guild"},
        "mageGuild3": {"cost": {"wood": 5, "mercury": 6, "ore": 5, "sulfur": 6,
                                "crystal": 6, "gems": 6, "gold": 1000}, "wiki_page": "Mage_Guild"},
        "mageGuild4": {"cost": {"wood": 5, "mercury": 8, "ore": 5, "sulfur": 8,
                                "crystal": 8, "gems": 8, "gold": 1000}, "wiki_page": "Mage_Guild"},
        "mageGuild5": {"cost": {"wood": 5, "mercury": 10, "ore": 5, "sulfur": 10,
                                "crystal": 10, "gems": 10, "gold": 1000}, "wiki_page": "Mage_Guild"},
        # 跨族特色建筑（只收会被住宅/升级住宅依赖到的）
        "library": {"cost": {"gold": 1500, "wood": 5, "ore": 5, "mercury": 5,
                             "sulfur": 5, "crystal": 5, "gems": 5}, "wiki_page": "Library"},
        "necromancyAmplifier": {"cost": {"gold": 1000}, "wiki_page": "Necromancy_Amplifier"},
        "stables": {"cost": {"gold": 2000, "wood": 10}, "wiki_page": "Stables"},
    }
    return out


def verify_common_costs_from_wiki(common):
    """从 wiki HTML 复核通用建筑成本数字，返回不一致清单（空=一致）。"""
    errs = []
    # Fort page: Fort / Citadel / Castle
    body, _ = wiki_body("Fort")
    seg = body[body.rfind("<table", 0, body.find("Fortifications")):]
    for r in split_top_rows(seg)[1:]:
        t = text_of(r)
        nm = None
        for k in ("Fort", "Citadel", "Castle"):
            if ("\n" + k) in r or (" " + k + " ") in t or t.startswith(k):
                nm = k
        cost = parse_cost_cell(r)
        key = {"Fort": "fort", "Citadel": "citadel", "Castle": "castle"}.get(nm or "")
        if key and cost and cost != common[key]["cost"]:
            errs.append({"page": "Fort", "key": key, "wiki": cost, "should_be": common[key]["cost"]})
    # Mage_Guild page
    body, _ = wiki_body("Mage_Guild")
    seg = body[body.rfind("<table", 0, body.find("Structure")):]
    for r in split_top_rows(seg)[1:]:
        t = text_of(r)
        m = re.match(r"Mage Guild Level (\d)", t)
        if not m:
            continue
        key = "mageGuild" + m.group(1)
        cost = parse_cost_cell(r)
        if cost and cost != common[key]["cost"]:
            errs.append({"page": "Mage_Guild", "key": key, "wiki": cost, "should_be": common[key]["cost"]})
    # Village_Hall page
    body, _ = wiki_body("Village_Hall")
    seg = body[body.rfind("<table", 0, body.find("Structure")):]
    for r in split_top_rows(seg)[1:]:
        t = text_of(r)
        for label, key in (("Town Hall", "townHall"), ("City Hall", "cityHall"), ("Capitol", "capitol")):
            if t.startswith(label):
                cost = parse_cost_cell(r)
                if cost != common[key]["cost"]:
                    errs.append({"page": "Village_Hall", "key": key, "wiki": cost, "should_be": common[key]["cost"]})
    # 行内成本页
    for page, key in (("Tavern", "tavern"), ("Blacksmith", "blacksmith"),
                      ("Marketplace", "marketplace"), ("Resource_Silo", "resourceSilo"),
                      ("Library", "library"), ("Necromancy_Amplifier", "necromancyAmplifier"),
                      ("Stables", "stables")):
        body, _ = wiki_body(page)
        cost, _seg = parse_inline_cost(body)
        if cost is None:
            errs.append({"page": page, "key": key, "wiki": None, "should_be": common[key]["cost"],
                         "note": "no Building cost line"})
        elif cost != common[key]["cost"]:
            errs.append({"page": page, "key": key, "wiki": cost, "should_be": common[key]["cost"]})
    return errs


# ─────────────────────────── 主抽取 ───────────────────────────

def norm_req(x):
    return x


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    boot_path = os.path.join(VCMI_CFG, "buildingsLibrary.json")
    library = load_vcmi_json(boot_path)
    game_config = load_vcmi_json(os.path.join(VCMI_CFG, "gameConfig.json"))
    difficulty = load_vcmi_json(os.path.join(VCMI_CFG, "difficulty.json"))

    creatures_by_id = json.load(open(BATTLESIM_CREATURES, encoding="utf-8"))
    common = wiki_common_building_costs()
    common_errs = verify_common_costs_from_wiki(common)

    meta = {
        "sources": {},
        "wiki_checks": [],
    }

    def md5(p):
        h = hashlib.md5()
        with open(p, "rb") as f:
            h.update(f.read())
        return h.hexdigest()

    for p in (boot_path, os.path.join(VCMI_CFG, "gameConfig.json"),
              os.path.join(VCMI_CFG, "difficulty.json"), BATTLESIM_CREATURES):
        meta["sources"][p] = {"md5": md5(p), "bytes": os.path.getsize(p)}

    buildings_out = {}
    creatures_out = {}

    for fac in FACTIONS:
        fpath = os.path.join(VCMI_CFG, "factions", fac + ".json")
        cpath = os.path.join(VCMI_CFG, "creatures", fac + ".json")
        meta["sources"][fpath] = {"md5": md5(fpath), "bytes": os.path.getsize(fpath)}
        meta["sources"][cpath] = {"md5": md5(cpath), "bytes": os.path.getsize(cpath)}

        fj = load_vcmi_json(fpath)
        fkey = list(fj.keys())[0]
        town = fj[fkey]["town"]
        vb = town["buildings"]
        vcreatures = load_vcmi_json(cpath)

        # ---- wiki 住宅表（成本/生长/兵种文本） ----
        wiki_rows = parse_dwelling_table(fac)
        wiki_by_name = {r["wiki_name"]: r for r in wiki_rows}

        # ---- 兵种（id 为 VCMI creatures 里的 index，与 h3mtxt CreatureType 对齐） ----
        level_pairs = town["creatures"]  # 7 对 [base, upgraded]
        cre = {}
        for pair in level_pairs:
            for cname in pair:
                cv = vcreatures[cname]
                idx = cv["index"]
                b = creatures_by_id.get(str(idx))
                if b is None:
                    raise RuntimeError("creature id %d (%s) missing in creatures-by-id.json" % (idx, cname))
                cre[cname] = {
                    "id": idx,
                    "name": b["name"],
                    "faction": fac,
                    "level": cv["level"],
                    "upgrades": cv.get("upgrades") or [],
                    "attack": b["attack"], "defense": b["defense"],
                    "dmg_min": b["dmg_min"], "dmg_max": b["dmg_max"],
                    "health": b["health"], "speed": b["speed"],
                    "growth": b["growth"], "cost": b["cost"],
                    "ai_value": b["ai_value"],
                    "ranged": b["ranged"], "shots": b["shots"],
                    "flying": b["flying"], "size": b["size"],
                    "special": b["special"],
                    "vcmi_creature_key": cname,
                }
        creatures_out[fac] = cre

        # ---- 建筑 ----
        bl = {}
        OPS = ("allOf", "anyOf", "noneOf")

        def reqs_of(v):
            """VCMI requires/upgrades -> 直接前提名集合（跳过 allOf 等操作符）。"""
            out = set()

            def walk(x):
                if isinstance(x, str):
                    if x not in OPS:
                        out.add(x)
                elif isinstance(x, list):
                    for y in x:
                        walk(y)

            for x in (v.get("requires") or []):
                walk(x)
            if v.get("upgrades"):
                out.add(v["upgrades"])
            return out

        for bname, bval in vb.items():
            if bval is None:
                continue
            # VCMI: buildingsLibrary 是各族共享的默认定义，族文件按 key 覆盖
            lib = library.get(bname) or {}
            merged = dict(lib)
            if isinstance(bval, dict):
                merged.update(bval)
            bl[bname] = {
                "key": bname,
                "vcmi": merged,
                "requires": sorted(reqs_of(merged)),
            }

        # 住宅 -> 兵种/生长/wiki 行
        for lvl in range(1, 8):
            base_key = "dwellingLvl%d" % lvl
            upg_key = "dwellingUpLvl%d" % lvl
            pair = level_pairs[lvl - 1]
            base_creature, upg_creature = pair[0], pair[1] if len(pair) > 1 else None
            # wiki row 顺序 = 同一 lvl 的两行（base, upg）
            wb = wiki_rows[(lvl - 1) * 2]
            wu = wiki_rows[(lvl - 1) * 2 + 1]
            for key, wk, cname in ((base_key, wb, base_creature), (upg_key, wu, upg_creature)):
                e = bl[key]
                e["kind"] = "dwelling"
                e["level"] = lvl
                e["is_upgrade"] = key == upg_key
                e["wiki_name"] = wk["wiki_name"]
                e["wiki_page"] = wk["wiki_page"]
                e["cost"] = wk["cost"]
                e["produce"] = {"creature": cname, "per_week": wk["growth"]}
                e["creature"] = cname
                e["wiki_growth"] = wk["growth"]
                e["wiki_creature_text"] = wk["creature_text"]

        # 其余建筑：通用/特色，成本表来自 wiki
        special_cost = {}
        for f in FACTIONS:
            pass
        # 特色建筑映射（按 VCMI 建筑 key + 族）
        special_map = {
            ("castle", "special2"): ("stables", "Stables"),
            ("tower", "special3"): ("library", "Library"),
            ("necropolis", "special2"): ("necromancyAmplifier", "Necromancy_Amplifier"),
        }
        for bname, e in bl.items():
            if e.get("kind"):
                continue
            e["kind"] = "common" if bname in common else "special"
            e["wiki_name"] = bname
            e["wiki_page"] = common.get(bname, {}).get("wiki_page", "")
            e["cost"] = dict(common.get(bname, {}).get("cost", {}))
            prod = {}
            if "produce" in e["vcmi"]:
                prod.update(e["vcmi"]["produce"])
            if not prod and bname in common and "produce" in common[bname]:
                prod.update(common[bname]["produce"])
            # VCMI 里普通产金建筑的金币名是 "gold"（无 creature 键）
            e["produce"] = prod
            if e["kind"] == "special" and (fac, bname) in special_map:
                ck, wpage = special_map[(fac, bname)]
                e["cost"] = dict(common[ck]["cost"])
                e["wiki_page"] = wpage
                e["wiki_name"] = wpage.replace("_", " ")
            # 特色建筑没有 wiki 成本且也不是需求链上的 -> 保留但标 unknown
            e["growth_bonus"] = None

        # 要塞/城堡 生长加成（wiki Fort 页）：Citadel +50%，Castle +100%
        for key, t in (("citadel", "citadel"), ("castle", "castle")):
            if key in bl:
                bl[key]["growth_bonus"] = 0.5 if key == "citadel" else 1.0

        buildings_out[fac] = {
            "faction": fac,
            "buildings": {
                k: {kk: vv for kk, vv in v.items() if kk != "vcmi"}
                | ({"vcmi_extra": {k2: v2 for k2, v2 in v["vcmi"].items()
                                   if k2 in ("produce", "bonuses", "warMachine",
                                             "marketModes", "mode", "id", "type",
                                             "configuration", "mode")}}
                   if v.get("vcmi") else {})
                for k, v in bl.items()
            },
            "dwelling_table_raw": wiki_rows,
        }

    # 通用建筑 wiki 复核
    meta["common_cost_check_errors"] = common_errs

    # 矿场日收入（wiki Mine 页）
    mine_page = os.path.join(WIKI_HTML, "Mine")
    mine_body, _ = wiki_body("Mine")
    mine_text = text_of(mine_body)
    meta["sources"][mine_page] = {"md5": md5(mine_page), "bytes": os.path.getsize(mine_page)}
    meta["mine_income_wiki_text"] = mine_text[:600]
    meta["mine_income_wiki_line"] = line_of(mine_page, "Sawmill produces")

    # 起始资源（difficulty.json human.knight = Normal）
    meta["start_resources_human_knight"] = difficulty["human"]["knight"]["resources"]
    meta["start_resources_source"] = os.path.join(VCMI_CFG, "difficulty.json")
    meta["buildings_per_turn_cap"] = game_config["settings"]["towns"]["buildingsPerTurnCap"]
    meta["buildings_per_turn_cap_source_line"] = line_of(
        os.path.join(VCMI_CFG, "gameConfig.json"), "buildingsPerTurnCap")

    # 写出
    with open(os.path.join(OUT_DIR, "h3_buildings.json"), "w", encoding="utf-8") as f:
        json.dump(buildings_out, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(OUT_DIR, "h3_creatures.json"), "w", encoding="utf-8") as f:
        json.dump(creatures_out, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(OUT_DIR, "extract_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1, sort_keys=True)

    write_tsv(buildings_out, creatures_out)
    print("buildings.json:", sum(len(v["buildings"]) for v in buildings_out.values()), "buildings,",
          len(buildings_out), "factions")
    print("creatures.json:", sum(len(v) for v in creatures_out.values()), "creatures")
    print("common cost check errors:", len(common_errs))
    for e in common_errs:
        print("  ERR", e)
    return 0 if not common_errs else 1


def write_tsv(buildings_out, creatures_out):
    cols = ["faction", "building", "kind", "level", "is_upgrade", "wiki_name",
            "creature", "per_week", "wood", "ore", "mercury", "sulfur", "crystal",
            "gems", "gold", "produce_gold", "produce_wood", "produce_ore",
            "produce_mercury", "produce_sulfur", "produce_crystal", "produce_gems",
            "requires", "wiki_page"]
    with open(os.path.join(OUT_DIR, "h3_buildings.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for fac in FACTIONS:
            for bname, e in sorted(buildings_out[fac]["buildings"].items()):
                cost = e.get("cost") or {}
                prod = {}
                for k, v in (e.get("produce") or {}).items():
                    if k != "creature" and isinstance(v, (int, float)):
                        prod[k] = v
                row = {
                    "faction": fac, "building": bname, "kind": e.get("kind", ""),
                    "level": e.get("level", ""), "is_upgrade": e.get("is_upgrade", ""),
                    "wiki_name": e.get("wiki_name", ""), "creature": e.get("creature", ""),
                    "per_week": (e.get("produce") or {}).get("per_week", ""),
                    "requires": ",".join(e.get("requires") or []),
                    "wiki_page": e.get("wiki_page", ""),
                }
                for r in RESOURCES:
                    row[r] = cost.get(r, 0)
                for r in RESOURCES:
                    row["produce_" + r] = prod.get(r, "")
                f.write("\t".join(str(row.get(c, "")) for c in cols) + "\n")

    ccols = ["faction", "key", "id", "name", "level", "upgrades_key", "attack", "defense",
             "dmg_min", "dmg_max", "health", "speed", "growth", "cost", "ai_value",
             "ranged", "shots", "flying", "special"]
    with open(os.path.join(OUT_DIR, "h3_creatures.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(ccols) + "\n")
        for fac in FACTIONS:
            for cname, c in sorted(creatures_out[fac].items(),
                                   key=lambda kv: (kv[1]["level"], kv[1]["id"])):
                row = {
                    "faction": fac, "key": cname, "id": c["id"], "name": c["name"],
                    "level": c["level"], "upgrades_key": ",".join(c["upgrades"]),
                    "attack": c["attack"], "defense": c["defense"],
                    "dmg_min": c["dmg_min"], "dmg_max": c["dmg_max"],
                    "health": c["health"], "speed": c["speed"], "growth": c["growth"],
                    "cost": c["cost"], "ai_value": c["ai_value"],
                    "ranged": c["ranged"], "shots": c["shots"], "flying": c["flying"],
                    "special": "; ".join(c["special"]),
                }
                f.write("\t".join(str(row.get(c2, "")) for c2 in ccols) + "\n")


if __name__ == "__main__":
    sys.exit(main())
