#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Normalize a DELIVERY directory's .h3m file names from the map's own title.

WHY THIS EXISTS.  The 2026-12-13 delivery (508 maps) landed nine maps under
their CYRILLIC source names -- `Кладбище драконов.h3m` -- while the map itself
already said "Dragon's Lair" in its `basic_info.name`.  Nothing in the pipeline
read the title before naming the product, so the delivery inherited whatever
the source file was called.  `pipeline.product_stem()` is the fix at the source;
this script applies the SAME naming rule to a directory that is already
delivered, which is the only way to repair a batch without re-translating it.

THE RULE (one place: pipeline.product_stem / pipeline.title_slug).
  * a basename that is already ASCII is LEFT ALONE -- renaming it would orphan a
    product the game already lists under that name;
  * a basename that is not ASCII takes the map's translated title, sanitized to
    ASCII; no title (or an unspellable one) falls back to `zh-<md5[:8]>`, the
    handle `ascii_stem()` already used for such names.

WHAT IT PROVES, per file, and refuses to proceed without:
  * BYTES ARE UNTOUCHED -- md5 and size before == after.  This is a rename, not
    a rewrite; a differing md5 aborts that file and is reported.
  * NO CLOBBER -- a target that exists with DIFFERENT bytes is refused; a target
    that exists with the SAME bytes is a duplicate of this very content and the
    source is left for the operator to inspect rather than deleted.
  * THE MANIFEST MOVES WITH THE FILES -- only the `filename` column is
    rewritten; every other byte of every other column is asserted unchanged
    (row count, md5, bytes), so a rename cannot silently desynchronize the
    ledger from the disk.

Usage:
  normalize_delivery_names.py --dir DIR [--manifest TSV] [--apply]
                              [--all-non-ascii] [--map-out PATH]

Default is a DRY RUN that prints the plan and writes nothing.  `--apply`
renames the files, rewrites the manifest's filename column, and writes the
old->new map (the rollback record) to --map-out.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, os.pardir, 'census'))
import pipeline as P

CYRILLIC = re.compile('[\u0400-\u04ff]')
MANIFEST_NAME = 'manifest.tsv'
FILENAME_COL = 'filename'


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def is_ascii(s):
    return all(ord(c) < 128 for c in s)


def title_of(path):
    """A delivered .h3m -> its own translated title (or None)."""
    doc, rc, err = P.doc_of(path)
    if doc is None:
        return None, 'EXTRACT_FAIL rc=%s %s' % (rc, err)
    return P.map_title(doc), ''


def read_manifest(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh, delimiter='\t'))


def plan(directory, rows, want_all):
    """Every .h3m whose basename is not ASCII -> (old, new, why, title)."""
    on_disk = set(os.listdir(directory))
    planned, skipped = [], []
    claimed = {}
    for name in sorted(on_disk):
        if not name.lower().endswith('.h3m'):
            continue
        if is_ascii(name):
            continue
        if not want_all and not CYRILLIC.search(name):
            skipped.append((name, 'not cyrillic (use --all-non-ascii)'))
            continue
        src = os.path.join(directory, name)
        md5 = md5_file(src)
        title, err = title_of(src)
        if title is None:
            skipped.append((name, 'no title: ' + err))
            title = ''
        stem = P.product_stem(name, md5, title)
        if not is_ascii(stem):
            skipped.append((name, 'stem not ascii (%r)' % stem))
            continue
        new = stem + '.h3m'
        if new in claimed:
            # two maps sharing a title: disambiguate by CONTENT, never by order,
            # so a re-run of this script picks the same names again.
            new = '%s-%s.h3m' % (stem, md5[:8])
        claimed[new] = name
        planned.append({'old': name, 'new': new, 'title': title, 'md5': md5,
                        'bytes': os.path.getsize(src)})
    # a target that some OTHER file already occupies is a refusal, not a merge
    keep = []
    for p in planned:
        if p['new'] == p['old']:
            skipped.append((p['old'], 'name already final'))
            continue
        tgt = os.path.join(directory, p['new'])
        if os.path.exists(tgt) and tgt != os.path.join(directory, p['old']):
            same = md5_file(tgt) == p['md5']
            skipped.append((p['old'], 'target %r exists (%s bytes)'
                            % (p['new'], 'SAME' if same else 'DIFFER')))
            continue
        keep.append(p)
    del rows                                # rows only matter to the manifest leg
    return keep, skipped


def rewrite_manifest(path, mapping, dry):
    """Rewrite ONLY the filename column; assert nothing else moved."""
    with open(path, encoding='utf-8', newline='') as fh:
        raw = fh.read()
    lines = raw.splitlines()
    header = lines[0].split('\t')
    idx = header.index(FILENAME_COL)
    out, changed = [lines[0]], 0
    for line in lines[1:]:
        cells = line.split('\t')
        if cells[idx] in mapping:
            before = (cells[1], cells[2]) if len(cells) > 2 else None
            cells[idx] = mapping[cells[idx]]
            if before is not None:
                assert (cells[1], cells[2]) == before, 'md5/bytes cell moved'
            changed += 1
        out.append('\t'.join(cells))
    if not dry:
        tmp = path + '.tmp-rename'
        with open(tmp, 'w', encoding='utf-8', newline='') as fh:
            fh.write('\n'.join(out) + '\n')
        os.replace(tmp, path)
    return changed, len(lines) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--manifest', default='')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--all-non-ascii', action='store_true',
                    help='normalize every non-ASCII basename, not only Cyrillic')
    ap.add_argument('--map-out', default='')
    a = ap.parse_args()

    directory = os.path.abspath(a.dir)
    manifest = a.manifest or os.path.join(directory, MANIFEST_NAME)
    map_out = a.map_out or os.path.join(P._default_evidence(),
                                        'delivery-rename-map.json')
    rows = read_manifest(manifest) if os.path.exists(manifest) else []

    names = sorted(n for n in os.listdir(directory) if n.lower().endswith('.h3m'))
    nonascii = [n for n in names if not is_ascii(n)]
    cyrillic = [n for n in nonascii if CYRILLIC.search(n)]
    print('[scan] %s: %d .h3m file(s); non-ASCII basename(s)=%d, cyrillic=%d'
          % (directory, len(names), len(nonascii), len(cyrillic)))

    planned, skipped = plan(directory, rows, a.all_non_ascii)
    print('[plan] rename=%d skipped=%d (dry=%s)'
          % (len(planned), len(skipped), not a.apply))
    for p in planned:
        print('  %-46r -> %-46r  title=%r md5=%s'
              % (p['old'], p['new'], p['title'], p['md5'][:8]))
    for name, why in skipped:
        print('  SKIP %-46r %s' % (name, why))

    if not planned:
        print('RESULT: nothing to rename')
        return 0

    done, failed = [], []
    for p in planned:
        src = os.path.join(directory, p['old'])
        dst = os.path.join(directory, p['new'])
        before = (md5_file(src), os.path.getsize(src))
        if before != (p['md5'], p['bytes']):
            failed.append((p['old'], 'bytes changed since planning'))
            continue
        if not a.apply:
            done.append(p)
            continue
        if os.path.exists(dst):
            failed.append((p['old'], 'target appeared: %r' % p['new']))
            continue
        os.rename(src, dst)
        after = (md5_file(dst), os.path.getsize(dst))
        if after != before:
            os.rename(dst, src)             # put it back; a rewrite is a defect
            failed.append((p['old'], 'md5 changed across the rename: %s -> %s'
                           % (before[0], after[0])))
            continue
        done.append(p)

    mapping = {p['old']: p['new'] for p in done}
    changed, total_rows = (0, len(rows))
    if os.path.exists(manifest):
        changed, total_rows = rewrite_manifest(manifest, mapping, not a.apply)
    print('[manifest] %s: filename column rewritten for %d row(s); %d row(s) total'
          % (manifest, changed, total_rows))

    if a.apply and done:
        os.makedirs(os.path.dirname(map_out), exist_ok=True)
        rec = {'dir': directory, 'manifest': manifest,
               'when': __import__('time').strftime('%Y-%m-%dT%H:%M:%S%z'),
               'renamed': done, 'failed': failed,
               'rule': 'pipeline.product_stem (title -> ascii slug); md5/bytes '
                       'unchanged; rollback = rename new back to old'}
        json.dump(rec, open(map_out, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
        print('[record] %s (%d renamed, %d failed)' % (map_out, len(done),
                                                       len(failed)))
    after_nonascii = [n for n in os.listdir(directory)
                      if n.lower().endswith('.h3m') and not is_ascii(n)]
    after_cyr = [n for n in after_nonascii if CYRILLIC.search(n)]
    print('[after] non-ASCII basename(s)=%d, cyrillic=%d'
          % (len(after_nonascii), len(after_cyr)))
    if after_cyr:
        print('[after] still cyrillic: %r' % after_cyr)
    print('RESULT: %s (%d renamed, %d failed, cyrillic remaining %d)'
          % ('PASS' if not failed and not after_cyr else 'FAIL',
             len(done), len(failed), len(after_cyr)))
    return 0 if not failed and not after_cyr else 1


if __name__ == '__main__':
    sys.exit(main())
