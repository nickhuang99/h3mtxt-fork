#!/usr/bin/env python3
"""scan_hero_avail.py — find Team maps whose human-color starting hero is disabled.

WHAT IT LOOKS FOR. In a HoMM3 .h3m map, `additional_info.heroes_availability`
is a 20-byte bitmask (156 hero types + 4 padding bits): true = the hero is
available, false = the hero is disabled in Map Specifications -> Heroes or
already placed. A player with `players.<color>.can_be_human == true` names a
`starting_hero.type` (0..155, 255 = None). If that type's availability bit is
false, the map offers a human a starting hero the map itself disables.
(Why that matters is an INFERENCE, not a game-measured fact: the game may be
unable to place the advertised starting hero.)

SCOPE.
  * the game Maps directory: every `.h3m`/`.H3M` entry that is NOT a symlink
    (the ~7,000 `mod-*` symlinks point into /home/nick/diabloforum/maps and
    are listed only as symlink rows; their targets are NOT modified by the fix)
  * /home/nick/diabloforum/maps/<subdir>/*.h3m delivery files (md5-deduped)

Every row of the JSONL is one file (or symlink) row, keyed by md5; the actual
h3mtxt decode runs once per unique md5.  The h3mtxt binary must be the
RoE-capable build (see H3MTXT below).

Usage:
  python3 scan_hero_avail.py [--game-dir DIR] [--deliv-dir DIR] [--h3mtxt BIN]
      [--jobs N] [--out-jsonl FILE] [--out-tsv FILE]
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import subprocess
import sys
import time

DEFAULT_GAME = "/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps"
DEFAULT_DELIV = "/home/nick/diabloforum/maps"
# RoE-capable h3mtxt: the fork build in the ground (build-native) rejects
# Restoration of Erathia maps (MapFormat 0x0E) — 3273 of the game-dir maps —
# while this verify binary (with the roe patch) reads them.
DEFAULT_H3MTXT = "/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt"

COLORS = ("red", "blue", "tan", "green", "orange", "purple", "teal", "pink")


def clean_str(s):
    """Make a h3mtxt string JSON-safe: lone surrogateescape bytes -> U+FFFD."""
    if s is None:
        return None
    return s.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def strip_comments(text):
    out = []
    i, n, in_str, esc = 0, len(text), False, False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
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


def read_header_prefix(binary, path, max_bytes=1 << 22):
    """Run h3mtxt and read stdout only up to the end of heroes_availability.

    h3mtxt writes format, basic_info, players, additional_info{..., heroes_availability, ...}
    in that order; tiles/objects (the huge tail) come after.  Killing the
    process once the heroes_availability object closes keeps one map's scan at
    a few KB instead of megabytes.

    Returns (text, complete).  complete=False means stdout hit EOF before the
    heroes_availability closing brace (caller falls back to a full parse).
    """
    proc = subprocess.Popen([binary, path, "/dev/stdout"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    buf = bytearray()
    complete = False
    try:
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            buf += chunk
            i = buf.find(b'"heroes_availability"')
            if i >= 0:
                j = buf.find(b"}", i)
                if j >= 0:
                    complete = True
                    break
            if len(buf) > max_bytes:
                break
    finally:
        proc.kill()
        proc.wait()
    return bytes(buf), complete


def parse_prefix(binary, path):
    """Return (status, info_dict).  status is 'ok' or 'error:<reason>'."""
    raw, complete = read_header_prefix(binary, path)
    if not raw:
        return "error:h3mtxt failed (empty stdout)", None
    if not complete:
        # stdout ended without heroes_availability — either h3mtxt failed
        # (stderr) or the document is unusual; re-run fully to get the reason.
        p = subprocess.run([binary, path, "/dev/stdout"],
                           capture_output=True)
        err = p.stderr.decode("utf-8", "replace").strip().splitlines()
        reason = (err[-1][:160] if err else "no heroes_availability in output")
        return "error:" + reason, None
    text = raw.decode("utf-8", "surrogateescape")
    k = text.find('"heroes_availability"')
    j = text.find("}", k)
    cut = text[:j + 1] + "\n}}\n"
    try:
        doc = json.loads(strip_comments(cut))
    except Exception as e:  # noqa: BLE001
        return "error:prefix parse: " + str(e)[:120], None
    try:
        ha = doc["additional_info"]["heroes_availability"]
        players = doc["players"]
        basic = doc.get("basic_info", {})
    except KeyError as e:
        return "error:missing key " + str(e), None
    keys = list(ha.keys())
    # h3mtxt writes one field per bit in enum order: 0..155 heroes, 156..159 padding
    if len(keys) != 160 or keys[:4] != ["orrin", "valeska", "edric", "sylvia"]:
        return "error:unexpected heroes_availability key order", None
    false_bits = [i for i, kx in enumerate(keys) if i < 156 and ha[kx] is False]
    human = []
    offenders = []
    for color in COLORS:
        p = players.get(color)
        if not p:
            continue
        ch = p.get("can_be_human")
        is_human = bool(ch) if not isinstance(ch, bool) else ch
        sh = p.get("starting_hero") or {}
        ty = sh.get("type")
        if isinstance(ty, int) and 0 <= ty <= 155:
            if is_human:
                human.append({"color": color, "type": ty, "name": keys[ty]})
                if ha.get(keys[ty]) is False:
                    offenders.append({"color": color, "type": ty, "name": keys[ty]})
    info = {
        "format": doc.get("format"),
        "is_playable": basic.get("is_playable"),
        "map_name": basic.get("name"),
        "human_starting_heroes": human,
        "offenders": offenders,
        "human_start_disabled": len(offenders),
        "availability_false_count": len(false_bits),
    }
    return "ok", info


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def enumerate_rows(game_dir, deliv_dir):
    rows = []
    # game dir: real files + symlink entries (symlinks are listed, never followed for edit)
    mod_targets = set()
    links = []
    for name in sorted(os.listdir(game_dir)):
        if not name.lower().endswith(".h3m"):
            continue
        p = os.path.join(game_dir, name)
        if os.path.islink(p):
            target = os.readlink(p)
            abs_target = target if os.path.isabs(target) else os.path.join(game_dir, target)
            real = os.path.realpath(abs_target)
            is_mod = name.startswith("mod-")
            if is_mod:
                mod_targets.add(real)
            links.append({"path": p, "link_target": abs_target, "real_target": real,
                          "is_mod_target_link": is_mod})
        elif os.path.isfile(p):
            rows.append({"path": p, "set": "game_real", "link_target": None,
                         "is_mod_target": False})
    for lk in links:
        rows.append({"path": lk["path"], "set": "game_symlink", "link_target": lk["link_target"],
                     "real_target": lk["real_target"],
                     "is_mod_target": lk["real_target"] in mod_targets,
                     "is_mod_target_link": lk["is_mod_target_link"]})
    # delivery dirs: <deliv>/<subdir>/*.h3m regular files (one level)
    if deliv_dir and os.path.isdir(deliv_dir):
        for sub in sorted(os.listdir(deliv_dir)):
            sd = os.path.join(deliv_dir, sub)
            if not os.path.isdir(sd):
                continue
            for name in sorted(os.listdir(sd)):
                if not name.lower().endswith(".h3m"):
                    continue
                p = os.path.join(sd, name)
                if os.path.isfile(p) and not os.path.islink(p):
                    rows.append({"path": p, "set": "deliv", "link_target": None,
                                 "is_mod_target": os.path.realpath(p) in mod_targets})
    return rows, mod_targets


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game-dir", default=DEFAULT_GAME)
    ap.add_argument("--deliv-dir", default=DEFAULT_DELIV)
    ap.add_argument("--h3mtxt", default=os.environ.get("H3MTXT", DEFAULT_H3MTXT))
    ap.add_argument("--jobs", type=int, default=24)
    ap.add_argument("--out-jsonl", default=None)
    ap.add_argument("--out-tsv", default=None)
    a = ap.parse_args(argv)

    if not os.path.exists(a.h3mtxt):
        sys.stderr.write("no h3mtxt binary at %s\n" % a.h3mtxt)
        return 1

    t0 = time.time()
    rows, mod_targets = enumerate_rows(a.game_dir, a.deliv_dir)
    real_rows = [r for r in rows if r["set"] != "game_symlink"]
    print("rows=%d real=%d symlink=%d mod_targets=%d"
          % (len(rows), len(real_rows), sum(1 for r in rows if r["set"] == "game_symlink"),
             len(mod_targets)), file=sys.stderr)

    # md5 every real/regular file once
    def _md5(r):
        r["md5"] = md5_file(r["path"])
        r["size"] = os.path.getsize(r["path"])
        return r
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        real_rows = list(ex.map(_md5, real_rows))
    md5_of_path = {r["path"]: r["md5"] for r in real_rows}
    # symlink rows: resolve md5 via the target's md5 (target may be a deliv file)
    for r in rows:
        if r["set"] == "game_symlink":
            rt = r["real_target"]
            r["md5"] = md5_of_path.get(rt) or (md5_file(rt) if os.path.isfile(rt) else None)
            r["size"] = os.path.getsize(rt) if os.path.isfile(rt) else None

    # unique md5 -> representative path (prefer game_real, then deliv, then a
    # symlink target outside both scopes so every symlink row still gets fields)
    rep = {}
    for r in sorted(real_rows, key=lambda x: (0 if x["set"] == "game_real" else 1, x["path"])):
        rep.setdefault(r["md5"], r["path"])
    for r in rows:
        if r["set"] == "game_symlink" and r.get("md5") and r["md5"] not in rep:
            rep[r["md5"]] = r["real_target"]
    print("unique_md5=%d" % len(rep), file=sys.stderr)

    def _scan(item):
        md5, path = item
        st, info = parse_prefix(a.h3mtxt, path)
        return md5, st, info

    scanned = {}
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for md5, st, info in ex.map(_scan, rep.items(), chunksize=4):
            scanned[md5] = (st, info)

    # emit rows: md5 rows for real files + symlink rows
    meta = {}
    for md5, (st, info) in scanned.items():
        ok = st == "ok"
        meta[md5] = {
            "md5": md5,
            "status": st,
            "format": info["format"] if ok else None,
            "is_playable": info["is_playable"] if ok else None,
            "map_name": clean_str(info["map_name"]) if ok else None,
            "human_starting_heroes": info["human_starting_heroes"] if ok else [],
            "offenders": info["offenders"] if ok else [],
            "human_start_disabled": info["human_start_disabled"] if ok else None,
            "availability_false_count": info["availability_false_count"] if ok else None,
            "representative_path": rep[md5],
        }

    out_jsonl = []
    for r in rows:
        m = meta.get(r["md5"])
        rec = {
            "set": r["set"],
            "path": r["path"],
            "md5": r["md5"],
            "size": r.get("size"),
            "link_target": r.get("link_target"),
            "is_mod_target": bool(r.get("is_mod_target")),
            "status": m["status"] if m else "no_md5",
        }
        if m:
            for k in ("format", "is_playable", "map_name", "human_starting_heroes",
                      "offenders", "human_start_disabled", "availability_false_count"):
                rec[k] = m[k]
        out_jsonl.append(rec)

    by_md5 = {}
    for r in out_jsonl:
        if r["set"] != "game_symlink":
            by_md5.setdefault(r["md5"], []).append(r)

    ok_n = sum(1 for m in meta.values() if m["status"] == "ok")
    bad_n = len(meta) - ok_n
    match_md5 = sorted(m for m, v in meta.items() if v["status"] == "ok" and v["human_start_disabled"] > 0)
    summary = {
        "rows": len(rows),
        "real_files": len(real_rows),
        "game_real": sum(1 for r in rows if r["set"] == "game_real"),
        "game_symlink": sum(1 for r in rows if r["set"] == "game_symlink"),
        "deliv_files": sum(1 for r in rows if r["set"] == "deliv"),
        "unique_md5": len(meta),
        "scan_ok_md5": ok_n,
        "scan_error_md5": bad_n,
        "error_reasons": _top(meta),
        "match_md5": len(match_md5),
        "match_game_real_files": sum(1 for r in out_jsonl if r["set"] == "game_real" and r["md5"] in set(match_md5)),
        "match_deliv_files": sum(1 for r in out_jsonl if r["set"] == "deliv" and r["md5"] in set(match_md5)),
        "match_symlink_rows": sum(1 for r in out_jsonl if r["set"] == "game_symlink" and r["md5"] in set(match_md5)),
        "match_symlink_mod_rows": sum(1 for r in out_jsonl if r["set"] == "game_symlink" and r["md5"] in set(match_md5) and r.get("is_mod_target")),
        "match_deliv_mod_target_files": sum(1 for r in out_jsonl if r["set"] == "deliv" and r["md5"] in set(match_md5) and r.get("is_mod_target")),
        "match_game_real_is_mod_target": sum(1 for r in out_jsonl if r["set"] == "game_real" and r["md5"] in set(match_md5) and r.get("is_mod_target")),
        "elapsed_sec": round(time.time() - t0, 1),
    }

    if a.out_jsonl:
        with open(a.out_jsonl, "w", encoding="utf-8") as fp:
            for r in out_jsonl:
                fp.write(json.dumps(r, ensure_ascii=False) + "\n")
    if a.out_tsv:
        cols = ["md5", "set", "is_mod_target", "format", "is_playable", "human_start_disabled",
                "availability_false_count", "human_colors", "offenders", "path", "link_target", "status"]
        with open(a.out_tsv, "w", encoding="utf-8") as fp:
            fp.write("\t".join(cols) + "\n")
            for r in out_jsonl:
                if r["status"] != "ok" or not r.get("human_start_disabled"):
                    continue
                cells = [
                    r["md5"], r["set"], str(r["is_mod_target"]), str(r["format"]),
                    str(r["is_playable"]), str(r["human_start_disabled"]),
                    str(r["availability_false_count"]),
                    ",".join("%s:%d:%s" % (h["color"], h["type"], h["name"]) for h in r["human_starting_heroes"]),
                    ",".join("%s:%d:%s" % (o["color"], o["type"], o["name"]) for o in r["offenders"]),
                    r["path"], r["link_target"] or "", r["status"],
                ]
                fp.write("\t".join(cells) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def _top(meta):
    from collections import Counter
    c = Counter(v["status"] for v in meta.values() if v["status"] != "ok")
    return dict(c.most_common(10))


if __name__ == "__main__":
    sys.exit(main())
