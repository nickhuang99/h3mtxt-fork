#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_demo_summary.py — condense demo/*.day1.json into demo/summary.json.

Run:  python3 tools/battlesim/build_demo_summary.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "demo")


def main():
    summary = {}
    for f in sorted(os.listdir(D)):
        if not f.endswith(".day1.json"):
            continue
        with open(os.path.join(D, f), encoding="utf-8") as fp:
            j = json.load(fp)
        mp = {}
        for c, p in j["players"].items():
            if not p["heroes"]:
                mp[c] = {"hero": None, "note": "; ".join(p.get("notes", []))}
                continue
            h = p["heroes"][0]
            wins = [b for b in p["battles"] if b["battle"].get("winner") == "A"]
            loss = [b for b in p["battles"] if b["battle"].get("winner") == "B"]
            unk = [b for b in p["battles"] if b["battle"].get("winner") == "unknown"]
            mp[c] = {
                "hero": h["name"], "type": h["type"], "level": h["level"],
                "class": h.get("class"), "attack": h["attack"],
                "defense": h["defense"], "troops": h["troops"],
                "troops_source": h["troops_source"],
                "movement_points": h["movement_points"],
                "slowest_speed": h["slowest_speed"],
                "reachable_tiles": h["reachable_tiles"],
                "army_strength": h["army_strength"],
                "towns_reachable": len(p["towns"]),
                "rewards_reachable": len(p["resources"]),
                "battles_total": len(p["battles"]),
                "wins": len(wins), "losses": len(loss), "unknown": len(unk),
                "battle_list": [{
                    "x": b["x"], "y": b["y"], "kind": b["kind"],
                    "creature": b.get("creature"), "quantity": b.get("quantity"),
                    "winner": b["battle"].get("winner"),
                    "rounds": b["battle"].get("rounds"),
                    "aliveA": b["battle"].get("aliveA"),
                    "aliveB": b["battle"].get("aliveB"),
                } for b in p["battles"]],
                "notes": p.get("notes", []),
            }
        summary[f.replace(".day1.json", "")] = {
            "map": j["map"], "size": j["size"], "levels": j["levels"],
            "difficulty": j["difficulty"], "players": mp,
        }
    out = os.path.join(D, "summary.json")
    with open(out, "w", encoding="utf-8") as fp:
        json.dump(summary, fp, ensure_ascii=False, indent=1)
    print("wrote", out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
