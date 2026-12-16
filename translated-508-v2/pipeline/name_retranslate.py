#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""name_retranslate.py -- LENGTH-CONSTRAINED re-translation of hero names.

WHY NOT TRUNCATE
----------------
The HD engine's hero-name buffer is 20 bytes INCLUDING the NUL terminator, so
the usable payload is 19 bytes (measured 2026-12-17).  Cutting "Imperial Japanese
Expeditionary Force" to 19 bytes gives "Imperial Japanese Ex" -- half a word --
and for a CJK source a mid-character slice yields an illegal byte sequence, a
second crash source.  So an over-long name is RE-DERIVED from the source under a
byte budget: the translator is told the budget, and a rendering that does not fit
is offered a shorter alternative, never sliced.

This is the "constrained re-translation request" `name_length_guard.py`'s refusal
tells an operator to run.  Every rewrite is recorded so the report can show
  before(value/bytes) -> after(value/bytes)
for each field.

USAGE
  python3 name_retranslate.py --scan before.tsv --out mapping.json
  python3 name_retranslate.py --apply mapping.json --dir <products-dir> --out <dir>

`--apply` is the ONLY writer, and it goes through h3mtxt: it re-reads the
product, replaces exactly the recorded field bodies, and re-encodes.  It refuses
(rc=2) when the product is not there or when the rewrite would not fit.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'census'))
import name_length_guard as G          # the ONE 19-byte payload criterion
import catalog as CAT                  # the one byte-level JSONC scanner

SETTINGS = '/home/nick/.gopi/settings.json'
MODEL = 'deepseek-chat'
# The OpenAI-compatible leg.  `settings.json`'s `base_url` answers the
# ANTHROPIC protocol (`…/anthropic`), which this caller does not speak, so the
# OpenAI path is named here -- the same constant pipeline.py uses.
API_URL = 'https://api.deepseek.com/v1/chat/completions'

# Where a map's ORIGINAL text may be found, in priority order.  No single tree
# holds all 508 sources: the corpus was assembled across several eras of the
# game directory (measured: `Freeport.h3m` is absent from the 12-05 full backup
# but present in the 12-12 pre-install backup).
DEFAULT_ORIG_DIRS = (
    '/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205',
    '/home/nick/workspace/h3m-i18n/pre-1000-install-backup-20261212-203020',
    '/home/nick/workspace/h3m-i18n/install-553-originals-backup-20261208-045634',
)

SYS_PROMPT = (
    "You shorten Heroes of Might and Magic III hero names to fit a HARD byte "
    "budget. Input: a JSON array of {name, bytes, budget, source}. Output ONLY "
    "{\"t\": [...]} with exactly the same number of elements.\n"
    "Rules:\n"
    "1. Each output is a readable English hero name or title, at most `budget` "
    "characters. ASCII only, so characters == bytes.\n"
    "2. Keep the MEANING: rank plus surname, or the epithet the source uses. "
    "Drop filler words; use standard abbreviations (Lt. Gen., Cmdr., St.) and "
    "prefer a shorter synonym over a clipped word.\n"
    "3. NEVER produce a truncated fragment: every output ends on a complete "
    "word. If the whole meaning cannot fit, keep the most identifying part "
    "(the surname or the epithet) whole.\n"
    "3b. `siblings` lists the map's OTHER hero names. Your output must not "
    "repeat any of them -- heroes in one scenario must stay distinguishable, so "
    "renaming one hero to another hero's name is a defect, not a shortening.\n"
    "4. No accents, no CJK, no typographic punctuation.\n"
    "5. If `source` is present, preserve what it says about the person; if it "
    "is empty, shorten the existing English name semantically.")


def _api(payload):
    s = json.load(open(SETTINGS))
    body = json.dumps({'model': MODEL,
                       'messages': [{'role': 'system', 'content': SYS_PROMPT},
                                    {'role': 'user', 'content': json.dumps(payload)}],
                       'response_format': {'type': 'json_object'},
                       'temperature': 0.2}).encode()
    req = urllib.request.Request(API_URL, body,
                                 {'Content-Type': 'application/json',
                                  'Authorization': 'Bearer ' + s['api_key']})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.load(r)
    return json.loads(out['choices'][0]['message']['content'])['t']


def shrink_whole_words(text, budget):
    """A name that still does not fit -> drop WHOLE WORDS from the front.

    This is NOT truncation: every character that survives belongs to a complete
    word, so a reader never sees `Dragon's La`.  Dropping the qualifiers is the
    same choice the SYS_PROMPT's rule 3 asks a translator to make ("keep the most
    identifying part"); it is applied here only after the model has been asked
    twice and still returned something too long, so it is a floor, not the
    preferred path -- and the caller records `shrink` so the report can show
    which fields needed it.
    """
    words = [w for w in text.split(' ') if w]
    while words and len(' '.join(words).encode('ascii', 'replace')) > budget:
        words.pop(0)
    return ' '.join(words)


def _find_source(dirs, fn):
    """The map's ORIGINAL, searched across the backup trees, or None.

    No single backup holds all 508 sources: the corpus was assembled from
    several eras of the game directory, so a name is looked for in each tree in
    the order given.  A miss is not an error -- the translator then shortens the
    existing English name semantically, which is recorded as `source: ''`.
    """
    for d in dirs:
        p = os.path.join(d, fn)
        if os.path.exists(p):
            return p
    return None


def source_names(orig_h3m):
    """The ORIGINAL map's hero names, in document order (context for the model)."""
    p = subprocess.run([CAT.H3MTXT, orig_h3m, '/dev/stdout'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return []
    try:
        strs, _, _ = CAT.scan_document(p.stdout)
    except CAT.ScanError:
        return []
    return [G._preview(G.body_bytes(body))
            for _segs, _s, _e, body in G.hero_name_strings(strs)]


def cmd_plan(a):
    rows = []
    for line in open(a.scan, encoding='utf-8'):
        parts = line.rstrip('\n').split('\t')
        if len(parts) < 4 or parts[0] == 'map' or not parts[2].isdigit():
            continue
        # Columns: map, field, bytes, scope[, value].  The 4-column form
        # (map/field/bytes/value) is still read, so an older evidence file
        # remains usable; `scope` defaults to the enforced set in that case.
        if len(parts) >= 5:
            scope, value = parts[3], parts[4]
        else:
            scope, value = 'enforced', parts[3]
        if scope != 'enforced':
            continue                    # report-only containers are not enforced
        if int(parts[2]) <= a.budget:
            continue
        rows.append({'map': parts[0], 'field': parts[1], 'bytes': int(parts[2]),
                     'value': value})
    print('fields over budget: %d' % len(rows), file=sys.stderr)
    by_map = {}
    for r in rows:
        by_map.setdefault(r['map'], []).append(r)
    mapping = []
    for fn in sorted(by_map):
        rs = by_map[fn]
        src = _find_source(a.orig_dirs, fn)
        names = source_names(src) if src else []
        pending = list(enumerate(rs))
        got_all = {}
        # Fit retry: a rendering that does not fit is RE-ASKED with a smaller
        # budget (never sliced).  Three rounds is enough for a name that only
        # misses by a couple of bytes; a fourth attempt at the same budget was
        # measured to return the same string.
        for round_no in range(3):
            if not pending:
                break
            req = [{'name': r['value'], 'bytes': r['bytes'],
                    'budget': a.budget - round_no,
                    'source': names[i] if i < len(names) else '',
                    'siblings': [x['value'] for j, x in enumerate(rs) if j != i],
                    'previous': got_all.get(i, '')}
                   for i, r in pending]
            got = None
            for attempt in range(3):
                try:
                    got = _api(req)
                    break
                except Exception as e:                 # network / quota / schema
                    print('  %s attempt %d: %s' % (fn, attempt + 1, e), file=sys.stderr)
            if not got or len(got) != len(req):
                print('TRANSLATION FAILED for %s round %d' % (fn, round_no + 1),
                      file=sys.stderr)
                break
            still = []
            for (i, r), new in zip(pending, got):
                if isinstance(new, dict):
                    new = (new.get('short') or new.get('name')
                           or new.get('output') or '')
                new = str(new).strip()
                if (all(ord(c) < 128 for c in new)
                        and len(new.encode('ascii', 'replace')) <= a.budget):
                    got_all[i] = new
                    continue
                got_all[i] = new            # keep the best-so-far for recording
                still.append((i, r))
            pending = still
        for i, r in enumerate(rs):
            new = got_all.get(i, '')
            shrunk = False
            if len(new.encode('ascii', 'replace')) > a.budget:
                short = shrink_whole_words(new, a.budget)
                if short:
                    new, shrunk = short, True
            nbytes = len(new.encode('ascii', 'replace'))
            mapping.append({'map': fn, 'field': r['field'], 'before': r['value'],
                            'before_bytes': r['bytes'], 'after': new,
                            'after_bytes': nbytes,
                            'fits': all(ord(c) < 128 for c in new) and nbytes <= a.budget,
                            'shrunk_whole_words': shrunk,
                            'source': names[i] if i < len(names) else ''})
            print('%-44s %-32s %2d -> %2d  %r'
                  % (fn, r['field'], r['bytes'], nbytes, new))
    bad = [m for m in mapping if not m['fits']]
    json.dump(mapping, open(a.out, 'w'), ensure_ascii=False, indent=1)
    print('wrote %d rewrite(s) to %s' % (len(mapping), a.out), file=sys.stderr)
    if bad:
        for m in bad:
            print('STILL TOO LONG: %s %s %r (%d bytes)'
                  % (m['map'], m['field'], m['after'], m['after_bytes']),
                  file=sys.stderr)
        return 2
    return 0


def _replace_field(doc, segs, new_text):
    """(doc_bytes, walk path, replacement) -> patched doc_bytes.

    The replacement is spliced over the string's OWN [start,end) byte span, then
    h3mtxt recomputes every length prefix and offset when it encodes.  No manual
    length arithmetic happens here, and no other byte of the document moves.
    """
    strs, _, _ = CAT.scan_document(doc)
    want = [str(x) for x in segs]
    for path, _field, start, end, _body in strs:
        if [str(x) for x in G._segments(path)] == want:
            return doc[:start] + b'"' + new_text.encode('ascii') + b'"' + doc[end:]
    return None


def cmd_apply(a):
    mapping = json.load(open(a.map, encoding='utf-8'))
    by_map = {}
    for m in mapping:
        by_map.setdefault(m['map'], []).append(m)
    os.makedirs(a.out_dir, exist_ok=True)
    rc_all = 0
    for fn in sorted(by_map):
        src = os.path.join(a.dir, fn)
        if not os.path.exists(src):
            print('MISSING product: %s' % src, file=sys.stderr)
            rc_all = 2
            continue
        p = subprocess.run([CAT.H3MTXT, src, '/dev/stdout'], capture_output=True)
        if p.returncode != 0 or not p.stdout:
            print('READ FAIL %s rc=%d' % (fn, p.returncode), file=sys.stderr)
            rc_all = 2
            continue
        doc = p.stdout
        ok = True
        for m in by_map[fn]:
            patched = _replace_field(doc, m['field'].replace('.[', '[').split('.'),
                                     m['after'])
            if patched is None:
                print('FIELD NOT FOUND %s %s' % (fn, m['field']), file=sys.stderr)
                ok = False
                break
            doc = patched
        if not ok:
            rc_all = 2
            continue
        # The guard runs BEFORE the write: an over-long name never reaches disk.
        try:
            G.enforce(doc, fn)
        except G.NameTooLong as e:
            print(e.render(), file=sys.stderr)
            rc_all = 2
            continue
        tmp = os.path.join(a.out_dir, fn + '.json')
        out = os.path.join(a.out_dir, fn)
        with open(tmp, 'wb') as fh:
            fh.write(doc)
        r = subprocess.run([CAT.H3MTXT, tmp, out], capture_output=True)
        if r.returncode != 0:
            tail = (r.stderr.decode('utf-8', 'replace').strip().splitlines() or [''])[-1]
            print('ENCODE FAIL %s rc=%d %s' % (fn, r.returncode, tail[:160]),
                  file=sys.stderr)
            rc_all = 2
            continue
        os.unlink(tmp)
        print('wrote %s' % out)
    return rc_all


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--scan', default='')
    ap.add_argument('--map', default='')
    ap.add_argument('--out', default='rename-mapping.json')
    ap.add_argument('--budget', type=int, default=G.NAME_MAX_BYTES)
    ap.add_argument('--orig-dir', action='append', dest='orig_dirs',
                    default=None,
                    help='a tree holding the ORIGINAL maps (repeatable; first hit wins)')
    ap.add_argument('--apply', dest='apply_map', default='')
    ap.add_argument('--dir', default='')
    ap.add_argument('--out-dir', default='')
    a = ap.parse_args(argv)
    if not a.orig_dirs:
        a.orig_dirs = list(DEFAULT_ORIG_DIRS)
    if a.apply_map:
        a.map, a.dir, a.out_dir = a.apply_map, a.dir, a.out_dir
        if not (a.dir and a.out_dir):
            ap.error('--apply needs --dir and --out-dir')
        return cmd_apply(a)
    if not a.scan:
        ap.error('--scan is required unless --apply is given')
    return cmd_plan(a)


if __name__ == '__main__':
    sys.exit(main())
