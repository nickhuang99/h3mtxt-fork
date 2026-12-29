#!/usr/bin/env python3
"""fix_hero_avail.py — set heroes_availability=true for human-color starting heroes.

Reads the scan output of scan_hero_avail.py and, for every map whose
human-color (can_be_human=true) starting_hero.type (0..155) is disabled in
additional_info.heroes_availability, flips ONLY those false->true booleans.

Per unique md5 (h3mtxt decode runs on one representative copy):
  1. decode original via h3mtxt stdout -> JSON text (kept as bytes; span edits)
  2. span-edit ONLY additional_info.heroes_availability.<hero>: false->true
     (edit_map.SpanScanner; every other byte of the JSON survives untouched)
  3. encode edited JSON with h3mtxt -> new .h3m bytes (keep the original's
     framing: gzip stays gzip, a raw payload stays raw)
  4. VERIFY by h3mtxt readback of the new bytes:
       a. human_start_disabled == 0, is_playable unchanged
       b. full-tree JSON diff: the JSON with the heroes_availability block
          masked has the SAME sha256 before/after; the block itself differs
          exactly at the target hero fields and only false -> true
       c. binary payload diff: same length, only 0->1 bits, all inside the
          20-byte heroes_availability bitmask, and the diff positions match
          the target hero indices (bit_offset = base + type//8, bit type%8)
  5. back up the original bytes (once per md5) into --backup-dir, check md5
  6. write every NON-mod-target copy of that md5 (game_real files under the
     Maps dir + deliv regular files) via temp file + os.replace, after
     confirming the copy's current md5 == scanned md5 and its mtime is older
     than --fresh-min minutes (in-flight translation batch protection)

mod-* symlink rows and the deliv files they point at (is_mod_target=true) are
listed in the report (--out-jsonl / --skipped-json) and NEVER modified.
"""
import argparse
import concurrent.futures as cf
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)
import edit_map  # SpanScanner / strip_comments
import scan_hero_avail as S

DEFAULT_H3MTXT = "/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt"
DEFAULT_BACKUP = "/home/nick/workspace/h3m-i18n/hero-avail-backup-20261229"
# Fallback encoder: the fork build carries the Medea control-character escape
# fix (3fab8de) so it can re-encode maps whose strings contain raw control
# bytes (the verify binary's JSON writer leaves them unescaped: 6 of 7216
# fixable md5 fail to encode there).  It cannot READ RoE maps, so it is only
# tried after the primary fails to encode.
FALLBACK_H3MTXT = "/home/nick/workspace/h3m-i18n/h3mtxt-fork/build-native/src/h3mtxt/h3mtxt"
DEFAULT_SCAN = os.path.join(HERE, "reports", "hero-avail-scan-20261229.jsonl")


def payload_and_framing(data):
    if data[:2] == b"\x1f\x8b":
        return gzip.decompress(data), True
    return data, False


def h3mtxt_stdout(binary, src):
    p = subprocess.run([binary, src, "/dev/stdout"], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        err = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError("h3mtxt read failed rc=%d %s" % (p.returncode, err[-1] if err else ""))
    return p.stdout


def masked_json_digest(binary, path):
    """sha256 of h3mtxt's JSON stdout with the heroes_availability block cut out,
    plus the block bytes.  Streams, so a huge map's JSON never sits in memory."""
    proc = subprocess.Popen([binary, path, "/dev/stdout"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    h = hashlib.sha256()
    key = b'"heroes_availability"'
    state = "pre"
    tail = b""
    block = bytearray()
    try:
        while True:
            chunk = proc.stdout.read(1 << 20)
            if not chunk:
                break
            if state == "pre":
                data = tail + chunk
                i = data.find(key)
                if i < 0:
                    keep = len(key) - 1
                    if len(data) > keep:
                        h.update(data[:-keep])
                        tail = data[-keep:]
                    else:
                        tail = data
                    continue
                h.update(data[:i + len(key)])
                tail = b""
                state = "in_block"
                data = data[i + len(key):]
            else:
                data = chunk
            if state == "in_block":
                j = data.find(b"}")
                if j < 0:
                    block += data
                    continue
                block += data[:j + 1]
                state = "post"
                h.update(data[j + 1:])
                continue
            if state == "post":
                h.update(data)
    finally:
        proc.kill()
        proc.wait()
    if tail:
        h.update(tail)
    if state != "post":
        raise RuntimeError("heroes_availability block not found in JSON output")
    return h.hexdigest(), bytes(block)


def parse_ha_block(block):
    txt = edit_map.strip_comments(block.decode("latin-1"))
    i = txt.find("{")
    return json.loads(txt[i:])


def hero_names_from_scan(rows):
    names = {}
    for r in rows:
        for h in r.get("human_starting_heroes") or []:
            names[h["type"]] = h["name"]
        for o in r.get("offenders") or []:
            names[o["type"]] = o["name"]
    return names


def fix_one(md5, rep_path, copies, binary, backup_dir, tmp_root, names, dry, keep_tmp, fallback=None):
    rec = {"md5": md5, "rep_path": rep_path, "copies": list(copies), "ok": False}
    work = os.path.join(tmp_root, md5)
    t0 = time.time()
    try:
        with open(rep_path, "rb") as fp:
            orig = fp.read()
        if hashlib.md5(orig).hexdigest() != md5:
            rec["error"] = "original md5 changed since scan"
            return rec
        payload_old, framed = payload_and_framing(orig)

        st, info_before = S.parse_prefix(binary, rep_path)
        if st != "ok":
            rec["error"] = st
            return rec
        rec["is_playable_before"] = info_before["is_playable"]
        rec["human_start_disabled_before"] = info_before["human_start_disabled"]
        targets = sorted({o["type"] for o in info_before["offenders"]})
        if not targets:
            rec["error"] = "no offenders at decode time"
            return rec
        rec["targets"] = targets
        rec["target_names"] = [names[t] for t in targets]

        # --- edit the h3mtxt JSON: only the flat heroes_availability block is
        # touched (a direct block scan, not a whole-document SpanScanner: the
        # JSON of a big map is tens of MB and a full scan is seconds/map).
        jb = h3mtxt_stdout(binary, rep_path)
        k = jb.find(b'"heroes_availability"')
        if k < 0:
            rec["error"] = "JSON has no heroes_availability key"
            return rec
        lb = jb.find(b"{", k)
        rb = jb.find(b"}", lb)
        if lb < 0 or rb < 0:
            rec["error"] = "heroes_availability block not found"
            return rec
        block = jb[lb:rb + 1]
        if b"{" in block[1:]:
            rec["error"] = "heroes_availability block is not flat"
            return rec
        new_block = block
        for t in targets:
            nm = names[t].encode()
            pat = re.compile(rb'"' + re.escape(nm) + rb'"(\s*:\s*)(true|false)')
            ms = pat.findall(new_block)
            if len(ms) != 1:
                rec["error"] = "field %s occurs %d times in block" % (names[t], len(ms))
                return rec
            if ms[0][1] != b"false":
                rec["error"] = "field %s is not false: %r" % (names[t], ms[0][1])
                return rec
            new_block = pat.sub(lambda mo, nm=nm: b'"' + nm + b'"' + mo.group(1) + b"true", new_block)
        if new_block == block:
            rec["error"] = "no block change"
            return rec
        # sanity: block still parses and differs only at the targets
        ha0 = parse_ha_block(b"{" + block[1:])
        ha1 = parse_ha_block(b"{" + new_block[1:])
        chg = [kx for kx in ha0 if ha0[kx] != ha1[kx]]
        if sorted(chg) != sorted(names[t] for t in targets):
            rec["error"] = "block edit changed %s" % chg[:8]
            return rec
        new_jb = jb[:lb] + new_block + jb[rb + 1:]
        del jb

        os.makedirs(work, exist_ok=True)
        edited_json = os.path.join(work, "edited.json")
        with open(edited_json, "wb") as fp:
            fp.write(new_jb)
        del new_jb
        new_h3m = os.path.join(work, "new.h3m")
        p = subprocess.run([binary, edited_json, new_h3m], capture_output=True)
        if p.returncode != 0 or not os.path.exists(new_h3m):
            err_txt = p.stderr.decode("utf-8", "replace")
            if fallback and "Control character" in err_txt and os.path.exists(fallback):
                rec2 = fix_one(md5, rep_path, copies, fallback, backup_dir, tmp_root,
                               names, dry, keep_tmp, fallback=None)
                rec2["fallback_binary"] = fallback
                return rec2
            rec["error"] = "h3mtxt encode failed: " + err_txt[-160:]
            return rec
        with open(new_h3m, "rb") as fp:
            new_data = fp.read()
        payload_new, _ = payload_and_framing(new_data)
        if not framed:
            new_data = payload_new  # original was uncompressed: keep it uncompressed

        # --- (c) binary payload diff
        if len(payload_old) != len(payload_new):
            rec["error"] = "payload length changed %d -> %d" % (len(payload_old), len(payload_new))
            return rec
        diffs = [i for i in range(len(payload_old)) if payload_old[i] != payload_new[i]]
        if not diffs:
            rec["error"] = "no binary difference"
            return rec
        if any((payload_old[i] & ~payload_new[i]) != 0 for i in diffs):
            rec["error"] = "a bit was cleared (1->0) in the binary diff"
            return rec
        want_off = {t // 8: 0 for t in targets}
        for t in targets:
            want_off[t // 8] |= 1 << (t % 8)
        bases = {d - t // 8 for d in diffs for t in targets}
        base_found = None
        for base in sorted(bases):
            if base < 0:
                continue
            if set(diffs) != {base + b for b in want_off}:
                continue
            if all((payload_old[base + b] ^ payload_new[base + b]) == m
                   for b, m in want_off.items()):
                base_found = base
                break
        if base_found is None:
            rec["error"] = "binary diff bits do not match the target hero bitmask"
            return rec
        rec["bitmask_offset"] = base_found
        rec["bits_flipped"] = sum(bin(payload_old[i] ^ payload_new[i]).count("1") for i in diffs)

        # --- (a) readback from the new bytes
        new_check = os.path.join(work, "new_check.h3m")
        with open(new_check, "wb") as fp:
            fp.write(new_data)
        st, info_after = S.parse_prefix(binary, new_check)
        if st != "ok":
            rec["error"] = "readback failed: " + st
            return rec
        rec["is_playable_after"] = info_after["is_playable"]
        rec["human_start_disabled_after"] = info_after["human_start_disabled"]
        if info_after["human_start_disabled"] != 0:
            rec["error"] = "human_start_disabled_after=%s" % info_after["human_start_disabled"]
            return rec
        if info_after["is_playable"] != info_before["is_playable"]:
            rec["error"] = "is_playable changed"
            return rec

        # --- (b) full-tree JSON diff
        d_before, blk_before = masked_json_digest(binary, rep_path)
        d_after, blk_after = masked_json_digest(binary, new_check)
        if d_before != d_after:
            rec["error"] = "full-tree JSON digest differs outside heroes_availability"
            return rec
        ha_before = parse_ha_block(blk_before)
        ha_after = parse_ha_block(blk_after)
        changed = [k for k in ha_before if ha_before[k] != ha_after.get(k)]
        want_names = [names[t] for t in targets]
        if sorted(changed) != sorted(want_names):
            rec["error"] = "block diff %s != targets %s" % (changed[:8], want_names[:8])
            return rec
        for k in changed:
            if not (ha_before[k] is False and ha_after[k] is True):
                rec["error"] = "block change %s not false->true" % k
                return rec
        rec["changed_fields"] = changed
        rec["digest_before"] = d_before
        rec["digest_after"] = d_after
        rec["md5_old"] = md5
        rec["md5_new"] = hashlib.md5(new_data).hexdigest()

        if dry:
            rec["ok"] = True
            rec["dry"] = True
            return rec

        # --- backup original once per md5
        os.makedirs(backup_dir, exist_ok=True)
        bname = "%s__%s" % (md5, os.path.basename(rep_path).replace("/", "_"))
        bpath = os.path.join(backup_dir, bname)
        if not os.path.exists(bpath):
            tmpb = bpath + ".tmp"
            with open(tmpb, "wb") as fp:
                fp.write(orig)
            os.replace(tmpb, bpath)
        with open(bpath, "rb") as fp:
            if hashlib.md5(fp.read()).hexdigest() != md5:
                rec["error"] = "backup md5 mismatch"
                return rec
        rec["backup"] = bpath

        # --- write every non-mod-target copy (temp + os.replace)
        written, skipped = [], []
        for path in copies:
            try:
                stt = os.stat(path)
                with open(path, "rb") as fp:
                    cur = fp.read()
            except OSError as e:
                skipped.append({"path": path, "why": "stat/read: %s" % e})
                continue
            if hashlib.md5(cur).hexdigest() != md5:
                skipped.append({"path": path, "why": "md5 changed since scan"})
                continue
            age_min = (time.time() - stt.st_mtime) / 60.0
            if age_min < FRESH_MIN:
                skipped.append({"path": path, "why": "mtime %.1f min ago (< %d min)" % (age_min, FRESH_MIN)})
                continue
            tmp = path + ".heroavail.tmp"
            with open(tmp, "wb") as fp:
                fp.write(new_data)
            os.replace(tmp, path)
            with open(path, "rb") as fp:
                ok_md5 = hashlib.md5(fp.read()).hexdigest() == rec["md5_new"]
            if not ok_md5:
                skipped.append({"path": path, "why": "md5 mismatch after write"})
                continue
            written.append(path)
        rec["written"] = written
        rec["skipped_copies"] = skipped
        rec["copies_written"] = len(written)
        rec["ok"] = len(written) > 0
        if not written:
            rec["error"] = "no copy written"
        return rec
    except Exception as e:  # noqa: BLE001
        rec["error"] = repr(e)[:300]
        return rec
    finally:
        rec["elapsed_sec"] = round(time.time() - t0, 2)
        if not keep_tmp:
            shutil.rmtree(work, ignore_errors=True)


FRESH_MIN = 30


def main(argv=None):
    global FRESH_MIN
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scan", default=DEFAULT_SCAN)
    ap.add_argument("--h3mtxt", default=os.environ.get("H3MTXT", DEFAULT_H3MTXT))
    ap.add_argument("--backup-dir", default=DEFAULT_BACKUP)
    ap.add_argument("--out-jsonl", default=None)
    ap.add_argument("--skipped-json", default=None)
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--fresh-min", type=int, default=30)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true", help="verify only, write nothing")
    ap.add_argument("--fallback-h3mtxt", default=FALLBACK_H3MTXT,
                    help="encoder used when the primary cannot re-encode a map (control-char JSON)")
    ap.add_argument("--keep-tmp", action="store_true")
    ap.add_argument("--tmp-root", default=None)
    a = ap.parse_args(argv)
    FRESH_MIN = a.fresh_min

    with open(a.scan, encoding="utf-8") as fp:
        rows = [json.loads(l) for l in fp]
    names = hero_names_from_scan(rows)
    if len(names) < 156:
        # fill any unseen hero name by index from h3mtxt's key order in one decode
        st, _ = S.parse_prefix(a.h3mtxt, default_rep(rows))
        # hero_names come from any decoded map's key list
    names = complete_names(a.h3mtxt, rows, names)

    groups = {}
    for r in rows:
        if r.get("status") != "ok" or not r.get("human_start_disabled"):
            continue
        if r["set"] == "game_symlink":
            continue
        g = groups.setdefault(r["md5"], {"copies": [], "mod_targets": [], "symlink_rows": []})
        (g["mod_targets"] if r.get("is_mod_target") else g["copies"]).append(r["path"])
    for r in rows:
        if r.get("status") == "ok" and r.get("human_start_disabled") and r["set"] == "game_symlink":
            g = groups.get(r["md5"])
            if g is not None:
                g["symlink_rows"].append(r["path"])

    fixable = {m: g for m, g in groups.items() if g["copies"]}
    only_mod = {m: g for m, g in groups.items() if not g["copies"]}
    skipped_save = {"only_mod_md5": only_mod, "mod_target_copies_of_fixable": {
        m: g["mod_targets"] for m, g in fixable.items() if g["mod_targets"]}}
    print("groups=%d fixable_md5=%d copies=%d only_mod_md5=%d mod_target_copies=%d"
          % (len(groups), len(fixable), sum(len(g["copies"]) for g in fixable.values()),
             len(only_mod), sum(len(g["mod_targets"]) for g in groups.values())), file=sys.stderr)
    if a.skipped_json:
        with open(a.skipped_json, "w", encoding="utf-8") as fp:
            json.dump(skipped_save, fp, ensure_ascii=False, indent=1)

    items = sorted(fixable.items())
    if a.limit:
        items = items[:a.limit]
    tmp_root = a.tmp_root or os.path.join(HERE, ".heroavail-tmp")
    os.makedirs(tmp_root, exist_ok=True)

    def _run(item):
        md5, g = item
        rep = sorted(g["copies"], key=lambda p: (0 if p.startswith("/home/nick/.wine32") else 1, p))[0]
        return fix_one(md5, rep, g["copies"], a.h3mtxt, a.backup_dir, tmp_root, names,
                       a.dry_run, a.keep_tmp, fallback=a.fallback_h3mtxt)

    results = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for rec in ex.map(_run, items):
            results.append(rec)
            if len(results) % 200 == 0:
                print("progress %d/%d ok=%d err=%d t=%.0fs" % (
                    len(results), len(items), sum(1 for r in results if r["ok"]),
                    sum(1 for r in results if not r["ok"]), time.time() - t0),
                    file=sys.stderr, flush=True)

    if a.out_jsonl:
        with open(a.out_jsonl, "w", encoding="utf-8") as fp:
            for r in results:
                fp.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(1 for r in results if r["ok"])
    summary = {
        "groups": len(groups), "fixable_md5": len(fixable), "processed": len(results),
        "ok": ok, "errors": len(results) - ok,
        "copies_written": sum(r.get("copies_written", 0) for r in results if r["ok"]),
        "copies_skipped_fresh_or_changed": sum(len(r.get("skipped_copies", [])) for r in results),
        "only_mod_md5_not_touched": len(only_mod),
        "mod_target_copies_not_touched": sum(len(g["mod_targets"]) for g in groups.values()),
        "dry_run": bool(a.dry_run),
        "elapsed_sec": round(time.time() - t0, 1),
        "error_samples": [{"md5": r["md5"], "error": r.get("error")} for r in results if not r["ok"]][:20],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def default_rep(rows):
    for r in rows:
        if r.get("status") == "ok" and r["set"] == "game_real":
            return r["path"]
    raise SystemExit("no game_real row in scan")


def complete_names(binary, rows, names):
    """The hero-name table is h3mtxt's heroes_availability key order. Read it
    from any decoded map's JSON so indices not seen in the scan are covered."""
    p = default_rep(rows)
    proc = subprocess.Popen([binary, p, "/dev/stdout"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    buf = bytearray()
    try:
        while True:
            ch = proc.stdout.read(65536)
            if not ch:
                break
            buf += ch
            i = buf.find(b'"heroes_availability"')
            if i >= 0 and buf.find(b"}", i) >= 0:
                break
    finally:
        proc.kill()
        proc.wait()
    k = bytes(buf).find(b'"heroes_availability"')
    blk = bytes(buf)[k:]
    j = blk.find(b"}")
    ha = parse_ha_block(blk[:j + 1])
    keys = list(ha.keys())
    out = {}
    for i, key in enumerate(keys):
        if i < 156:
            out[i] = key
    # cross-check against scan-derived names
    for i, nm in names.items():
        if i in out and out[i] != nm:
            raise SystemExit("hero name mismatch at %d: %s vs %s" % (i, out[i], nm))
    return out


if __name__ == "__main__":
    sys.exit(main())
