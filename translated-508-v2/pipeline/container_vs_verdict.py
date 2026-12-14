#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Which hero-name container actually predicts the crash? (the scope measurement)

The 20-byte buffer claim is a claim about ONE container. This script measures
each one separately against a delivery corpus's own verdict column -- for the
2026-12-13 delivery that is `manifest.tsv`'s `game_verified` (PASS vs
CRASH-ISOLATED), produced by loading every map into the SINGLE SCENARIO list,
the exact stage that crashes at 0x0045D613.

    python3 container_vs_verdict.py <delivery-dir>

Prints a per-map table and this summary:

    container        verdict            max  count>=21  maps
    starting_hero    PASS                20          0   485
    starting_hero    CRASH-ISOLATED      37         16    22
    heroes           PASS                36          9   485
    ...

A container whose long values appear freely in PASS maps is NOT the crashing
one, and enforcing on it would be a rule nobody could satisfy -- so the reading
decides the gate's scope (`name_length_guard.HERO_NAME_PARENTS`), and this
script is what a later reader re-runs before moving a container into that list.
"""
import os
import subprocess
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'census'))
import name_length_guard as NG
import catalog as CAT

ALL_PARENTS = NG.HERO_NAME_PARENTS + NG.HERO_NAME_FREE_PARENTS


def load_verdict(d):
    p = os.path.join(d, 'manifest.tsv')
    out = {}
    if not os.path.exists(p):
        return out
    for line in open(p, encoding='utf-8'):
        c = line.rstrip('\n').split('\t')
        if len(c) >= 4 and c[0] != 'filename':
            out[c[0]] = c[3]
    return out


def container_of(segs):
    for seg in reversed(segs[:-1]):
        if isinstance(seg, int):
            continue
        return seg
    return '?'


def one(path):
    name = os.path.basename(path)
    p = subprocess.run([CAT.H3MTXT, path, '/dev/stdout'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return name, {}
    try:
        strs, _, _ = CAT.scan_document(p.stdout)
    except CAT.ScanError:
        return name, {}
    out = {}
    for segs, _s, _e, body in NG.all_hero_name_strings(strs):
        c = container_of(segs)
        out[c] = max(out.get(c, 0), len(NG.body_bytes(body)))
    return name, out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 64
    d = argv[0]
    verdict = load_verdict(d)
    files = [os.path.join(d, n) for n in sorted(os.listdir(d))
             if n.lower().endswith('.h3m')]
    with Pool(16) as pool:
        rows = pool.map(one, files, chunksize=1)
    print('map\tverdict\t' + '\t'.join(ALL_PARENTS))
    agg = {}
    for name, mx in rows:
        v = verdict.get(name, '?')
        print('\t'.join([name, v] + [str(mx.get(c, 0)) for c in ALL_PARENTS]))
        for c in ALL_PARENTS:
            agg.setdefault((c, v), []).append(mx.get(c, 0))
    print()
    print('container\tverdict\tmax\tcount>%d\tmaps' % NG.NAME_MAX_BYTES)
    for c in ALL_PARENTS:
        for v in sorted({k[1] for k in agg if k[0] == c}):
            xs = agg[(c, v)]
            print('%s\t%s\t%d\t%d\t%d'
                  % (c, v, max(xs),
                     sum(1 for x in xs if x > NG.NAME_MAX_BYTES), len(xs)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
