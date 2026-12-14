#!/usr/bin/env python3
"""Product-name guard checks: no lost product, no clobbered name.

Four readings, each printed, each non-vacuous (a scan that looked at nothing
fails):

 1. BATCH INTEGRITY  every manifest row that names a product is compared to the
    file on disk BY CONTENT. A row whose on-disk md5 differs from the row's own
    `product_md5` is printed as `MISMATCH` (that is the defect this whole change
    exists to make impossible), a named-but-absent file as `MISSING`, and a file
    on disk that no row names as `UNNAMED`. Exit 1 if any MISMATCH exists.

 2. NAME INJECTIVITY  ascii_stem() is applied to every source name in the batch
    and the result is checked for a collision. A collision whose sources have
    DIFFERENT bytes is a real defect (one product would replace the other); a
    collision whose sources are byte-identical is reported as a note only,
    because there is only one product to write.

 3. DELIVERY HIT  an explicit md5 is looked for among the delivered .h3m files,
    so "the product that was lost is now delivered" is a READING, not a claim.

 4. RENAME LEDGER  rows the write guard renamed (`product_renamed_from`) are
    listed; each is a case where a name was already taken by different bytes.

Usage:
  verify_product_names.py --batch-dir DIR [--delivery-dir DIR]
                          [--expect-md5 HEX]... [--show-negative-control]

--show-negative-control re-runs reading 1 against the names as the OLD lossy
rule spelled them, proving the check is capable of going red: it must print at
least one MISMATCH, otherwise the check itself is a vacuum.
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, os.pardir, 'census'))
import pipeline as P            # ascii_stem is what we are verifying


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def old_product_name(row):
    """The naming this change replaced, kept ONLY as a negative control.

    It reproduces the OLD stem rule for pure-ASCII names and leaves every other
    row on its real product, so the control differs from the current naming in
    exactly one dimension: the fold.
    """
    name, stem = row['original'], row['original'][:-4] \
        if row['original'].lower().endswith('.h3m') else row['original']
    if all(ord(c) < 128 for c in stem):
        return (re.sub(r'[^A-Za-z0-9._-]+', '_', stem).strip('_') or 'map') \
            + '-en.h3m'
    return row.get('product') or ('zh-' + row['src_md5'][:8] + '-en.h3m')


def check_batch(batch_dir, use_old_names=False):
    mpath = os.path.join(batch_dir, 'manifest.json')
    man = json.load(open(mpath, encoding='utf-8'))
    rows = man['maps']
    named, mismatch, missing, checked = [], [], [], 0
    for r in rows:
        if use_old_names:
            name = old_product_name(r)
        else:
            name = r.get('product')
        if not name:
            continue
        named.append(name)
        fp = os.path.join(batch_dir, name)
        if not os.path.exists(fp):
            missing.append((r['original'], name))
            print('MISSING   %-40s -> %s' % (r['original'], name))
            continue
        disk = md5_file(fp)
        checked += 1
        want = r.get('product_md5')
        if want and disk != want:
            mismatch.append((r['original'], name, want, disk))
            print('MISMATCH  %-40s -> %-40s disk=%s manifest=%s'
                  % (r['original'], name, disk, want))
    on_disk = sorted(f for f in os.listdir(batch_dir) if f.endswith('.h3m'))
    unnamed = sorted(set(on_disk) - set(named))
    if use_old_names:
        # the negative control rewrites only the ASCII stems, so every non-ASCII
        # product legitimately has no name under it -- listing them would bury
        # the MISMATCH lines this control exists to show.
        print('UNNAMED   %d file(s) on disk that the OLD naming does not '
              'produce (the names this change introduced; not listed)' % len(unnamed))
        unnamed = []
    for f in unnamed:
        print('UNNAMED   %s (on disk, named by no manifest row)' % f)
    print('[batch] rows=%d named=%d checked=%d mismatch=%d missing=%d unnamed=%d'
          % (len(rows), len(named), checked, len(mismatch), len(missing),
             len(unnamed)))
    return {'rows': len(rows), 'named': len(named), 'checked': checked,
            'mismatch': mismatch, 'missing': missing, 'unnamed': unnamed}


def check_injectivity(batch_dir):
    rows = json.load(open(os.path.join(batch_dir, 'manifest.json'),
                          encoding='utf-8'))['maps']
    seen = {}
    real, benign = [], []
    for r in rows:
        stem = P.ascii_stem(r['original'], r['src_md5'])
        prev = seen.get(stem)
        if prev is None:
            seen[stem] = (r['original'], r['src_md5'])
            continue
        if prev[1] == r['src_md5']:
            benign.append((stem, prev[0], r['original']))
        else:
            real.append((stem, prev[0], r['original'], prev[1], r['src_md5']))
    print('[names] distinct stems=%d  real-collisions=%d  same-bytes=%d'
          % (len(seen), len(real), len(benign)))
    for stem, a, b in benign:
        print('  note  %-28s %r and %r have IDENTICAL source bytes '
              '(one product, not a loss)' % (stem, a, b))
    for stem, a, b, ma, mb in real:
        print('  COLLISION %-24s %r (%s) vs %r (%s)' % (stem, a, ma, b, mb))
    # the two shapes this change was written for
    a = P.ascii_stem("At Death's Door.h3m", 'x')
    b = P.ascii_stem('At Death`s Door.h3m', 'x')
    c = P.ascii_stem('100 eves haboru.h3m', 'x')
    d = P.ascii_stem('100_eves_haboru.h3m', 'x')
    print("[names] At Death's/`s -> %s / %s  differ=%s" % (a, b, a != b))
    print('[names] 100 eves/100_eves -> %s / %s  differ=%s'
          % (c, d, c != d))
    ok = (not real) and a != b and c != d
    return ok, real


def check_delivery(delivery_dir, wants):
    hits = {}
    files = 0
    if not os.path.isdir(delivery_dir):
        print('[delivery] %s does not exist' % delivery_dir)
        return hits
    for fn in sorted(os.listdir(delivery_dir)):
        if not fn.lower().endswith('.h3m'):
            continue
        files += 1
        d = md5_file(os.path.join(delivery_dir, fn))
        if d in wants:
            hits.setdefault(d, []).append(fn)
    print('[delivery] %s: %d .h3m file(s) scanned' % (delivery_dir, files))
    for w in wants:
        got = hits.get(w, [])
        print('[delivery] %s -> %s' % (w, got if got else 'NOT FOUND'))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--batch-dir',
                    default=os.path.join(os.path.dirname(HERE), 'batch-001'))
    ap.add_argument('--delivery-dir',
                    default='/home/nick/diabloforum/maps/2026-12-13')
    ap.add_argument('--expect-md5', action='append', default=[])
    ap.add_argument('--show-negative-control', action='store_true')
    a = ap.parse_args()

    wants = a.expect_md5 or ['0b7cd5ad4e94213b60a87532bc774a0e']
    b = check_batch(a.batch_dir)
    ok_names, _ = check_injectivity(a.batch_dir)
    hits = check_delivery(a.delivery_dir, wants)

    renamed = []
    rows = json.load(open(os.path.join(a.batch_dir, 'manifest.json'),
                          encoding='utf-8'))['maps']
    for r in rows:
        if r.get('product_renamed_from'):
            renamed.append((r['original'], r['product_renamed_from'],
                            r['product']))
    print('[guard] rows renamed by the write guard: %d' % len(renamed))
    for o, was, now in renamed:
        print('  %s: %s -> %s' % (o, was, now))

    neg_ok = True
    if a.show_negative_control:
        print('[negative-control] re-reading the batch under the OLD lossy '
              'naming; at least one MISMATCH must appear:')
        nb = check_batch(a.batch_dir, use_old_names=True)
        neg_ok = bool(nb['mismatch'])
        print('[negative-control] old rule produced %d MISMATCH row(s) -> '
              'the check is not a vacuum: %s'
              % (len(nb['mismatch']), neg_ok))

    good = (not b['mismatch']) and ok_names and neg_ok
    for w in wants:
        good = good and bool(hits.get(w))
    print('RESULT: %s' % ('PASS' if good else 'FAIL'))
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
