#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_creatures.py — build creatures-by-id.json from the offline H3 wiki mirror.

Inputs (read-only):
  * H3 wiki HTML mirror:   /home/nick/diabloforum/hero3/<Page>      (MediaWiki 1.23.5 dump)
  * CreatureType enum:     <repo>/src/h3mtxt/Map/Constants/CreatureType.h
                            (authoritative creature-id order used by h3mtxt JSON)

Output:
  * tools/battlesim/creatures-by-id.json
    { "<int id>": { name, page, level?, attack, defense, dmg_min, dmg_max, health,
                    speed, size, growth, ai_value, cost,
                    ranged, shots, flying, no_melee, double_attack,
                    retaliations (1|2|null=unlimited), attacker_no_retaliation,
                    ignores_range_penalty, undead, hates: [names], special: [bullets] } }

Every number is scraped from the wiki "Statistics" box on a creature page (one
box per creature; upgraded forms share a page, e.g. Pikeman/Halberdier).  The
box title is the creature name; ids come from the C++ enum (the wiki has no ids).

Run:  python3 tools/battlesim/extract_creatures.py [--check]
Zero dependencies (stdlib only).
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WIKI_DIR = os.environ.get("H3_WIKI_DIR", "/home/nick/diabloforum/hero3")
ENUM_H = os.path.join(REPO, "src", "h3mtxt", "Map", "Constants", "CreatureType.h")
OUT = os.path.join(HERE, "creatures-by-id.json")

# One page per creature pair / single creature (82 pages cover ids 0..144).
PAGES = [
    "Pikeman", "Archer", "Griffin", "Swordsman", "Monk", "Cavalier", "Archangel",
    "Centaur", "Dwarf", "Wood_Elf", "Pegasus", "Dendroid", "Unicorn", "Green_Dragon",
    "Gremlin", "Stone_Gargoyle", "Stone_Golem", "Mage", "Genie", "Naga", "Titan",
    "Imp", "Gog", "Hell_Hound", "Demon", "Pit_Fiend", "Efreeti", "Devil",
    "Skeleton", "Walking_Dead", "Wight", "Vampire", "Lich", "Black_Knight", "Bone_Dragon",
    "Troglodyte", "Harpy", "Beholder", "Medusa", "Minotaur", "Manticore", "Black_Dragon",
    "Goblin", "Wolf_Rider", "Orc", "Ogre", "Roc", "Cyclops", "Behemoth",
    "Gnoll", "Lizardman", "Serpent_Fly", "Basilisk", "Gorgon", "Wyvern", "Hydra",
    "Pixie",
    "Air_Elemental", "Water_Elemental", "Fire_Elemental", "Earth_Elemental",
    "Psychic_Elemental", "Magic_Elemental", "Ice_Elemental", "Storm_Elemental",
    "Energy_Elemental", "Magma_Elemental", "Firebird", "Phoenix",
    "Gold_Golem", "Diamond_Golem", "Azure_Dragon", "Crystal_Dragon", "Faerie_Dragon",
    "Rust_Dragon", "Enchanter", "Sharpshooter", "Halfling", "Peasant", "Boar",
    "Mummy", "Nomad", "Rogue", "Troll",
]

# CreatureType.h ids that are real creatures (0..144; 145..149 are war machines).
WAR_MACHINE_MIN_ID = 145

STAT_KEYS = ("Attack", "Defense", "Damage", "Health", "Speed", "Movement",
             "Size", "Shots", "Growth", "AI Value")

ROW_RE = re.compile(
    r"<td[^>]*>\s*(?:<a[^>]*>)?(" + "|".join(STAT_KEYS) +
    r")(?:</a>)?\s*</td>\s*<td[^>]*>(.*?)</td>", re.S)
HEAD_RE = re.compile(
    r'<th[^>]*bgcolor="6472A6"[^>]*colspan="2"[^>]*>\s*([^<]+?)\s*</th>')


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def read_enum():
    """Parse CreatureType.h -> [(id, enum_name)] for id 0..144."""
    src = open(ENUM_H, encoding="utf-8").read()
    body = src[src.index("enum class CreatureType"):]
    out = []
    for m in re.finditer(r"^\s*(\w+)\s*=\s*(-?\d+)\s*,", body, flags=re.M):
        val = int(m.group(2))
        if 0 <= val < WAR_MACHINE_MIN_ID:
            out.append((val, m.group(1)))
    out.sort()
    return out


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def enclosing_table(src, pos):
    """Return (start, end) of the balanced <table> enclosing pos."""
    depth = 0
    start = src.rfind("<table", 0, pos)
    for m in re.finditer(r"</?table\b", src[start:], flags=re.I):
        depth += -1 if m.group(0).startswith("</") else 1
        if depth == 0:
            return start, start + m.end()
    return start, len(src)


def special_items(block):
    """Extract the bullet list under <b>Special abilities:</b> (if any)."""
    i = block.find("<b>Special abilities:</b>")
    if i < 0:
        return []
    tail = block[i:]
    m = re.search(r"<td[^>]*>(.*?)</td>", tail, flags=re.S)
    txt = strip_tags(m.group(1) if m else tail)
    parts = [p.strip(" •\u00a0").strip() for p in re.split(r"[•\n]", txt)]
    return [p for p in parts if p]


def cost_of(block):
    """Gold cost from the 'Cost per troop' row (first numeric = gold)."""
    i = block.find("Cost per troop")
    if i < 0:
        return 0
    seg = block[i:i + 900]
    m = re.search(r"<br\s*/?>\s*(\d+)", seg)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)", strip_tags(seg))
    return int(m.group(1)) if m else 0


def parse_stats_rows(block, name):
    """Return {stat: raw_value_string} from the td-pair rows inside block."""
    rows = ROW_RE.findall(block)
    out = {}
    for k, v in rows:
        v = strip_tags(v)
        v = re.sub(r"\(x2\)", "", v).strip()        # Marksman "(x2)" annotation
        v = re.sub(r"\(\+\d+\)", "", v).strip()     # Growth "7 (+3)"
        if k not in out:
            out[k] = v
    return out


def parse_page(page):
    """Return [creature_dict] found on one wiki page (main Statistics table only)."""
    path = os.path.join(WIKI_DIR, page)
    if not os.path.exists(path):
        return []
    src = open(path, encoding="utf-8", errors="replace").read()
    heads = list(HEAD_RE.finditer(src))
    if not heads:
        return []
    seg = None
    for h in heads:
        nm = html.unescape(h.group(1)).strip()
        if not nm or nm.lower() == "statistics":
            continue
        a, b = enclosing_table(src, h.start())
        cand = src[a:b]
        if "Cost per troop" in cand:
            seg = cand
            break
    if seg is None:
        return []
    hs = [h for h in HEAD_RE.finditer(seg)
          if html.unescape(h.group(1)).strip()
          and html.unescape(h.group(1)).strip().lower() != "statistics"]
    out = []
    seen = set()
    for i, h in enumerate(hs):
        name = html.unescape(h.group(1)).strip()
        end = hs[i + 1].start() if i + 1 < len(hs) else len(seg)
        block = seg[h.end():end]
        if "Cost per troop" not in block:
            continue
        if norm(name) in seen:
            continue
        vals = parse_stats_rows(block, name)
        if not all(k in vals for k in ("Attack", "Defense", "Damage", "Health",
                                       "Speed", "Growth", "AI Value")):
            continue
        dnums = [int(x) for x in re.findall(r"\d+", vals["Damage"])]
        if not dnums:
            continue
        g = re.search(r"\d+", vals["Growth"])
        sh = re.search(r"\d+", vals.get("Shots", "0"))
        sz = re.search(r"\d+", vals.get("Size", "1"))
        e = {
            "name": name,
            "page": page,
            "attack": int(vals["Attack"]),
            "defense": int(vals["Defense"]),
            "dmg_min": dnums[0],
            "dmg_max": dnums[-1],
            "health": int(vals["Health"]),
            "speed": int(vals["Speed"]),
            "movement": vals.get("Movement", "").lower(),
            "size": int(sz.group(0)) if sz else 1,
            "shots": int(sh.group(0)) if sh else 0,
            "growth": int(g.group(0)) if g else 0,
            "ai_value": int(re.sub(r"[^0-9]", "", vals["AI Value"]) or 0),
            "cost": cost_of(block),
            "special": special_items(block),
        }
        flags(e)
        seen.add(norm(name))
        out.append(e)
    return out


def flags(e):
    """Derive boolean/trait fields from the wiki special-ability bullets."""
    items = e["special"]
    s = "; ".join(items).lower()
    e["ranged"] = any("ranged attack" in it.lower() for it in items)
    e["flying"] = e.get("movement") == "flying"
    e["no_melee"] = "no melee penalty" in s
    e["double_attack"] = "double attack" in s
    if "unlimited retaliations" in s:
        e["retaliations"] = None
    elif "two retaliations" in s:
        e["retaliations"] = 2
    else:
        e["retaliations"] = 1
    e["attacker_no_retaliation"] = "no enemy retaliation" in s
    e["ignores_range_penalty"] = "no range penalty" in s
    e["undead"] = any("undead" in it.lower() for it in items)
    hates = []
    for it in items:
        m = re.match(r"hates\s+([^,;]+)", it.strip(), flags=re.I)
        if m:
            hates.append(m.group(1).strip().lower())
    e["hates"] = hates
    e.pop("movement", None)


def build():
    enum = read_enum()
    by_norm = {}
    for page in PAGES:
        for e in parse_page(page):
            by_norm.setdefault(norm(e["name"]), e)
    out, missing = {}, []
    for cid, ename in enum:
        e = by_norm.get(norm(ename))
        if e is None:
            missing.append((cid, ename))
        else:
            out[str(cid)] = e
    return out, missing, enum


def main():
    out, missing, enum = build()
    if "--check" in sys.argv:
        print("enum ids:", len(enum), "table entries:", len(out))
        print("missing:", missing)
        for cid in ("0", "1", "2", "3", "41", "83", "13"):
            print(cid, json.dumps(out.get(cid), ensure_ascii=False))
        sys.exit(1 if missing else 0)
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(out, fp, ensure_ascii=False, indent=1, sort_keys=True)
    print("wrote", OUT, len(out), "entries")
    if missing:
        print("missing ids:", missing, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
