#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_heroes.py — build heroes-by-id.json from the offline H3 wiki mirror.

The map JSON only stores a hero's *type* id (HeroType enum) and optional custom
troops/primaries.  For "day 1" army strength and battle simulation we need the
default starting troops and the hero-class initial primary skills, both of which
are on the wiki:

  * per-hero page (<Name>): "Starting troops: <creature> <min>–<max> <prob>"
    (wiki hero pages, e.g. /home/nick/diabloforum/hero3/Orrin)
  * Hero_class page: "Initial primary skills and chances to rise them at 2-9
    and 10+ level-ups" table (wiki "Hero class")

Output: tools/battlesim/heroes-by-id.json
  { "<id>": { "name", "wiki", "class", "town",
              "primary": [attack, defense, power, knowledge],
              "primary_probs": {"2-9": [..4..], "10+": [..4..]},
              "starting_troops": [ {"creature", "min", "max", "prob"} ] } }
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WIKI_DIR = os.environ.get("H3_WIKI_DIR", "/home/nick/diabloforum/hero3")
HERO_H = os.path.join(REPO, "src", "h3mtxt", "Map", "Constants", "HeroType.h")
OUT = os.path.join(HERE, "heroes-by-id.json")

# HeroType.h enum names whose wiki page is spelled differently
WIKI_ALIAS = {"Darkstorm": "Darkstorn"}
# HeroType.h id 150 (LordHaart2) shares the wiki page with the Death Knight
# variant; the wiki has no separate page, so it is left without troops.


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def read_hero_enum():
    src = open(HERO_H, encoding="utf-8").read()
    body = src[src.index("enum class HeroType"):]
    out = []
    cls = town = None
    for line in body.split("\n"):
        m = re.match(r"\s*//\s*(.+?)\((\w+)\)\s*$", line)
        if m:
            cls, town = m.group(1).strip(), m.group(2).strip()
            continue
        m = re.match(r"\s*(\w+)\s*=\s*(\d+)\s*,", line)
        if m:
            out.append((int(m.group(2)), m.group(1), cls, town))
    return out


def wiki_page(name):
    if name in WIKI_ALIAS:
        return WIKI_ALIAS[name]
    n = re.sub(r"(\d+)$", "", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", n)


def parse_classes():
    """Hero_class page -> {class_name: {primary:[4], '2-9':[4], '10+':[4]}}"""
    p = os.path.join(WIKI_DIR, "Hero_class")
    src = open(p, encoding="utf-8", errors="replace").read()
    i = src.find("Initial primary skills")
    seg = src[i:src.find("</table>", i)]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", seg, flags=re.S)
    out = {}
    for r in rows:
        cells = [strip(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, flags=re.S)]
        if len(cells) < 14 or not cells[0] or not cells[2].isdigit():
            continue
        pct = [float(c.rstrip("%")) for c in cells[6:14] if c.endswith("%")]
        if len(pct) != 8:
            continue
        out[cells[0]] = {
            "primary": [int(cells[2]), int(cells[3]), int(cells[4]), int(cells[5])],
            "2-9": pct[:4],
            "10+": pct[4:8],
        }
    return out


def parse_troops(page):
    """Return list of {creature, min, max, prob} from a hero page."""
    path = os.path.join(WIKI_DIR, page)
    if not os.path.exists(path):
        return []
    src = open(path, encoding="utf-8", errors="replace").read()
    i = src.find("<b>Starting troops:</b>")
    if i < 0:
        return []
    tstart = src.find("<table", i)
    tend = src.find("</table>", tstart) if tstart >= 0 else -1
    if tstart < 0 or tend < 0:
        return []
    seg = src[tstart:tend]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", seg, flags=re.S)
    out = []
    for r in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S)
        if len(cells) < 3:
            continue
        name = strip(re.sub(r"<img[^>]+>", "", cells[0]))
        rng = strip(cells[1]).replace(" ", "")
        prob = strip(cells[2])
        nums = re.findall(r"\d+", rng)
        if not name or not nums:
            continue
        out.append({
            "creature": name,
            "min": int(nums[0]),
            "max": int(nums[-1]),
            "prob": prob,
        })
    return out


def build():
    classes = parse_classes()
    heroes = {}
    missing = []
    for hid, name, cls, town in read_hero_enum():
        wp = wiki_page(name)
        troops = parse_troops(wp)
        if not troops:
            missing.append((hid, name, wp))
        c = classes.get(cls, {})
        heroes[str(hid)] = {
            "name": name,
            "wiki": wp,
            "class": cls,
            "town": town,
            "primary": c.get("primary", [1, 1, 1, 1]),
            "primary_probs": {"2-9": c.get("2-9", [25, 25, 25, 25]),
                              "10+": c.get("10+", [25, 25, 25, 25])},
            "starting_troops": troops,
        }
    return heroes, missing


def main():
    heroes, missing = build()
    if "--check" in sys.argv:
        print("heroes:", len(heroes), "no-troops:", missing)
        for hid in ("0", "1", "58", "102", "144"):
            print(hid, json.dumps(heroes[hid], ensure_ascii=False))
        return
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(heroes, fp, ensure_ascii=False, indent=1, sort_keys=True)
    print("wrote", OUT, len(heroes), "entries; no-troops:", len(missing))


if __name__ == "__main__":
    main()
