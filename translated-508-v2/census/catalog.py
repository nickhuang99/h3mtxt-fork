#!/usr/bin/env python3
"""census_catalog.py — per-field residual-Chinese census over a map list.

WHAT THIS ANSWERS.  census_v9.py gives ONE number per map (zh total, whole
document).  This tool splits that same number by FIELD and by OCCURRENCE, so a
translator knows WHERE the residue still sits (a quest message? a hero
biography? a map name?) and can jump straight to the bytes.

THE CRITERION IS census_v9's, UNCHANGED — four steps, applied to one map's
h3mtxt output:

  1. run the pinned h3mtxt on the .h3m (bytes on stdout, never a file)
  2. re.sub(rb'\\\\udc([0-9a-fA-F]{2})', -> the single byte, raw)
  3. raw.decode('gbk', errors='replace')
  4. keep only runs matching [\\u4e00-\\u9fff]+ with len >= 2; sum their lengths

Step 2 is MANDATORY and is applied here too: a binary that emits \\udcNN
escapes (edcd4857) drops 血生 from 47820 to 5916 without it.  The pinned binary
4a77b5dc emits raw bytes (0 escapes), so restore is a no-op on it — which is
exactly why the per-field numbers and census_v9's whole-document number agree
on this corpus, and the selftest proves they do (arm 3).

WHY A BYTE-LEVEL SCANNER, NOT json.loads.  h3mtxt writes JSONC: `// Shadow of
Death` comment tails and raw non-UTF-8 bytes.  json.loads rejects both (measured:
UnicodeDecodeError byte 0xb4, then "Expecting property name enclosed in double
quotes").  So the document is parsed by a hand-written recursive-descent scanner
over BYTES: keys, string literals (with escape awareness), arrays, objects and
both comment forms.  Every value string keeps its span in the document, which
is what the byte offsets in the output are.

THE SPLIT IS EXHAUSTIVE, NOT A SAMPLE.  A map's document contains strings under
keys other than the seven fields (description, terrain names, artifact text...).
They are counted into `other`, and every map satisfies

    zh_total == fields_sum + other.zh

where zh_total is the WHOLE-DOCUMENT count — i.e. the number census_v9.py
reports for that map.  That identity is what makes the per-field breakdown a
decomposition of census_v9's number rather than a second, unrelated number.

OUTPUT
  <out>/residual-508-v2.tsv   one row per map: file, md5, zh_total,
                              then <field>_chars / <field>_runs for the seven
                              fields, then other_chars / other_runs
  <out>/<name>.json           per map: file, md5, parser_md5, size, zh_total,
                              fields_sum, per-field {chars, runs, occurr,
                              n_strings, spans[[start,end),...]}, other,
                              sha256 of the h3mtxt output

USAGE
  python3 census_catalog.py build  --todo FILE --out-dir DIR [--jobs 16]
  python3 census_catalog.py build  --maps DIR --out-dir DIR        # whole dir
  python3 census_catalog.py selftest
  python3 census_catalog.py sample-check --todo FILE --out-dir DIR [--n 6]
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zlib
from multiprocessing import Pool

H3MTXT = os.environ.get(
    'H3MTXT',
    '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt')
EXPECTED_MD5 = '4a77b5dc58bd9d33d338c6deff85716e'
MAPS = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps'
CENSUS_V9 = '/home/nick/workspace/h3m-tools/census_v9.py'

ESCAPE = re.compile(rb'\\udc([0-9a-fA-F]{2})')
IDEO = re.compile(r'[\u4e00-\u9fff]+')

FIELDS = ('message', 'proposal', 'biography', 'completion',
          'progress', 'text', 'name')

WS = b' \t\r\n'


# ---------------------------------------------------------------- criterion
def count_zh(raw):
    """census_v9 steps 2-4 on a byte string. -> (chars, runs, max_run)."""
    restored = ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), raw)
    text = restored.decode('gbk', 'replace')
    kept = [r for r in IDEO.findall(text) if len(r) >= 2]
    return sum(len(r) for r in kept), len(kept), max((len(r) for r in kept), default=0)


# ---------------------------------------------------------------- scanner
class ScanError(Exception):
    pass


def _skip(buf, i, n, comments=None):
    """Skip whitespace and BOTH comment forms. Returns the next index.

    Comment spans are COLLECTED when `comments` is given: census_v9's number is
    a whole-document GBK count, so a comment that itself carries GBK Chinese
    text is part of that number.  Bucketing it separately is what makes the
    decomposition an exact identity instead of a coincidence about this corpus
    (measured: h3mtxt's comments are English, so the bucket is 0 on real maps,
    and the trap arm below proves the scanner can carry a non-zero one).
    """
    while i < n:
        c = buf[i]
        if c in WS:
            i += 1
        elif c == 0x2f and i + 1 < n and buf[i + 1] == 0x2f:        # //
            j = i + 2
            while j < n and buf[j] not in (0x0a, 0x0d):
                j += 1
            if comments is not None:
                comments.append((i, j))
            i = j
        elif c == 0x2f and i + 1 < n and buf[i + 1] == 0x2a:        # /*
            j = buf.find(b'*/', i + 2)
            j = n if j < 0 else j + 2
            if comments is not None:
                comments.append((i, j))
            i = j
        else:
            break
    return i


def _string(buf, i, n):
    """At an opening quote. -> (next_i, start, end, body). start/end INCLUDE
    the quotes; body is the raw bytes between them, escapes untouched."""
    start = i
    j = i + 1
    while j < n:
        c = buf[j]
        if c == 0x5c:                                              # backslash
            j += 2
            continue
        if c == 0x22:                                              # quote
            return j + 1, start, j + 1, buf[i + 1:j]
        j += 1
    raise ScanError('unterminated string at byte %d' % start)


def parse_value(buf, i, n, comments=None):
    """Recursive descent over bytes. -> (next_i, node).

    node := ('str', start, end, body)
          | ('obj', [(key_bytes, key_start, key_end, node), ...])
          | ('arr', [node, ...])
          | ('lit', start, end)
    """
    i = _skip(buf, i, n, comments)
    if i >= n:
        raise ScanError('unexpected end of document')
    c = buf[i]
    if c == 0x22:
        i2, s, e, body = _string(buf, i, n)
        return i2, ('str', s, e, body)
    if c == 0x7b:                                                  # {
        i += 1
        items = []
        while True:
            i = _skip(buf, i, n, comments)
            if i >= n:
                raise ScanError('unterminated object')
            if buf[i] == 0x7d:                                     # }
                return i + 1, ('obj', items)
            if buf[i] != 0x22:
                raise ScanError('object key is not a string at byte %d' % i)
            i, ks, ke, kbody = _string(buf, i, n)
            i = _skip(buf, i, n, comments)
            if i >= n or buf[i] != 0x3a:                            # :
                raise ScanError('expected ":" at byte %d' % i)
            i, node = parse_value(buf, i + 1, n, comments)
            items.append((kbody, ks, ke, node))
            i = _skip(buf, i, n, comments)
            if i < n and buf[i] == 0x2c:
                i += 1
        # not reached
    if c == 0x5b:                                                  # [
        i += 1
        items = []
        while True:
            i = _skip(buf, i, n, comments)
            if i >= n:
                raise ScanError('unterminated array')
            if buf[i] == 0x5d:                                     # ]
                return i + 1, ('arr', items)
            i, node = parse_value(buf, i, n, comments)
            items.append(node)
            i = _skip(buf, i, n, comments)
            if i < n and buf[i] == 0x2c:
                i += 1
        # not reached
    # literal: number / true / false / null
    j = i
    while j < n and buf[j] not in b',}] \t\r\n':
        j += 1
    if j == i:
        raise ScanError('empty literal at byte %d' % i)
    return j, ('lit', i, j)


def walk(buf, node, path=(), out=None):
    """Collect every string value as (path, field, start, end, body).

    `field` is the LAST object key on the path — that is the field a string
    sits in (`name` inside `basic_info`, `message` inside a quest object, ...).
    """
    if out is None:
        out = []
    kind = node[0]
    if kind == 'str':
        field = None
        for p in reversed(path):
            if isinstance(p, bytes):
                field = p.decode('ascii', 'replace')
                break
        out.append((path, field, node[1], node[2], node[3]))
    elif kind == 'obj':
        for kbody, ks, ke, child in node[1]:
            walk(buf, child, path + (kbody,), out)
    elif kind == 'arr':
        for i, child in enumerate(node[1]):
            walk(buf, child, path + (i,), out)
    return out


def scan_document(buf):
    """bytes -> (strings, comment_spans, whole_doc_zh).

    Raises ScanError on a document the scanner cannot read end to end.
    """
    n = len(buf)
    comments = []
    i = _skip(buf, 0, n, comments)
    i, root = parse_value(buf, i, n, comments)
    tail = _skip(buf, i, n, comments)
    if tail != n:
        raise ScanError('trailing bytes after the root value at %d' % tail)
    strings = walk(buf, root)
    return strings, comments, count_zh(buf)


# ---------------------------------------------------------------- one map
def census_map(path):
    """One .h3m -> one complete record. Never raises: failure is a record."""
    rec = {'file': os.path.basename(path), 'st': 'ok'}
    try:
        blob = open(path, 'rb').read()
    except OSError as e:
        rec['st'] = 'error:read:' + str(e)[:120]
        return rec
    rec['md5'] = hashlib.md5(blob).hexdigest()
    rec['size'] = len(blob)
    p = subprocess.run([H3MTXT, path, '/dev/stdout'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        tail = (p.stderr.decode('utf-8', 'replace').strip().splitlines() or [''])[-1][:160]
        rec['st'] = 'error:parser:' + tail
        return rec
    buf = p.stdout
    rec['json_bytes'] = len(buf)
    rec['json_crc32'] = zlib.crc32(buf) & 0xffffffff
    try:
        strings, comments, (doc_zh, doc_runs, doc_max) = scan_document(buf)
    except ScanError as e:
        rec['st'] = 'error:scan:' + str(e)[:120]
        return rec
    fields = {f: {'chars': 0, 'runs': 0, 'max_run': 0, 'occurr': 0,
                  'n_strings': 0, 'spans': []} for f in FIELDS}
    other = {'chars': 0, 'runs': 0, 'n_strings': 0, 'spans': []}
    total_chars = 0
    total_runs = 0
    for path_, field, s, e, body in strings:
        chars, runs, mx = count_zh(body)
        total_chars += chars
        total_runs += runs
        if field in fields:
            f = fields[field]
            f['n_strings'] += 1
            if chars:
                f['chars'] += chars
                f['runs'] += runs
                f['max_run'] = max(f['max_run'], mx)
                f['occurr'] += 1
                f['spans'].append([s, e])
        else:
            other['n_strings'] += 1
            if chars:
                other['chars'] += chars
                other['runs'] += runs
                other['spans'].append([s, e])
    cchars = cruns = 0
    cspans = []
    for s_, e_ in comments:
        c, r_, _m = count_zh(buf[s_:e_])
        cchars += c
        cruns += r_
        if c:
            cspans.append([s_, e_])
    # n_blocks is the COMMENT count; n_comment_spans is how many of them carry
    # residue.  (A field named n_blocks next to an empty spans list invited a
    # misreading once already: 血生 has 201,326 comment tails, 0 with residue.)
    comments_rec = {'chars': cchars, 'runs': cruns, 'n_blocks': len(comments),
                    'n_with_residue': len(cspans), 'spans': cspans}
    rec['comments'] = comments_rec
    rec['zh_total'] = doc_zh
    rec['runs_total'] = doc_runs
    rec['max_run'] = doc_max
    rec['fields'] = fields
    rec['other'] = other
    rec['fields_sum'] = sum(f['chars'] for f in fields.values())
    rec['fields_runs'] = sum(f['runs'] for f in fields.values())
    rec['other_sum'] = other['chars']
    rec['comments_sum'] = cchars
    # The decomposition identity. A violation means the scanner lost or
    # duplicated a string; it is reported, never swallowed.
    rec['reconciles'] = (total_chars == doc_zh
                         and rec['fields_sum'] + rec['other_sum'] + cchars == doc_zh)
    rec['per_string_chars'] = total_chars
    rec['per_string_runs'] = total_runs
    rec['n_strings'] = len(strings)
    rec['parser_md5'] = parser_md5()
    return rec


def parser_md5():
    return hashlib.md5(open(H3MTXT, 'rb').read()).hexdigest()


# ---------------------------------------------------------------- build
TSV_COLS = (['file', 'md5', 'zh_total', 'runs_total', 'fields_sum', 'other_sum',
             'comments_chars']
            + [p for f in FIELDS for p in (f + '_chars', f + '_runs')])


def tsv_row(rec):
    row = [rec['file'], rec['md5'], rec['zh_total'], rec['runs_total'],
           rec['fields_sum'], rec['other_sum'], rec['comments_sum']]
    for f in FIELDS:
        d = rec['fields'][f]
        row += [d['chars'], d['runs']]
    return row


def safe_name(f):
    """A per-map JSON file name that keeps the map readable and is unambiguous."""
    return f + '.json'


def run_one(job):
    name, src, out_dir = job
    rec = census_map(src)
    with open(os.path.join(out_dir, safe_name(name)), 'w',
              encoding='utf-8', errors='surrogateescape') as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1, sort_keys=False)
        fh.write('\n')
    return name, rec


def build(a):
    os.makedirs(a.out_dir, exist_ok=True)
    if a.todo:
        rows = json.load(open(a.todo, encoding='utf-8'))
        names = [r['f'] for r in rows]
    else:
        names = sorted(f for f in os.listdir(a.maps) if f.lower().endswith('.h3m'))
    missing = [n for n in names if not os.path.exists(os.path.join(a.maps, n))]
    if missing:
        print('FATAL: %d map(s) named by the list are not in %s: %s'
              % (len(missing), a.maps, missing[:5]), file=sys.stderr)
        return 2
    jobs = [(n, os.path.join(a.maps, n), a.out_dir) for n in names]
    t0 = time.time()
    recs = {}
    bad = []
    with Pool(a.jobs) as pool:
        for k, (name, rec) in enumerate(pool.imap_unordered(run_one, jobs, chunksize=1), 1):
            recs[name] = rec
            if rec['st'] != 'ok':
                bad.append((name, rec['st']))
            if k % 50 == 0:
                print('  %d/%d  %.1fs' % (k, len(jobs), time.time() - t0),
                      file=sys.stderr, flush=True)
    ordered = [recs[n] for n in names]
    tsv = os.path.join(a.out_dir, 'residual-508-v2.tsv')
    with open(tsv, 'w', encoding='utf-8', errors='surrogateescape') as fh:
        fh.write('\t'.join(TSV_COLS) + '\n')
        for r in ordered:
            if r['st'] != 'ok':
                row = [r['file'], r.get('md5', ''), 0, 0, 0, 0, 0] + [0] * (2 * len(FIELDS))
            else:
                row = tsv_row(r)
            fh.write('\t'.join(str(x) for x in row) + '\n')
    non_recon = [r['file'] for r in ordered if r['st'] == 'ok' and not r['reconciles']]
    summary = {
        'parser_md5': parser_md5(),
        'maps': len(ordered),
        'ok': sum(1 for r in ordered if r['st'] == 'ok'),
        'failed': len(bad),
        'failed_list': bad[:10],
        'zh_total': sum(r.get('zh_total', 0) for r in ordered),
        'fields_sum': sum(r.get('fields_sum', 0) for r in ordered),
        'other_sum': sum(r.get('other_sum', 0) for r in ordered),
        'comments_sum': sum(r.get('comments_sum', 0) for r in ordered),
        'non_reconciling': non_recon,
        'secs': round(time.time() - t0, 1),
        'tsv': tsv,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if not bad and not non_recon else 1


# ---------------------------------------------------------------- selftest
def selftest(v):
    """Each arm pins one link of the chain.  A green run means the per-field
    numbers ARE census_v9's numbers, split."""
    bad = 0
    ran = 0

    def arm(name, ok, detail=''):
        nonlocal bad, ran
        ran += 1
        bad += not ok
        print('  %s %-58s %s' % ('ok ' if ok else 'BAD', name, detail))

    # 1. the parser pin
    md5 = parser_md5()
    arm('parser md5 == pin', md5 == EXPECTED_MD5, md5)

    # 2. the criterion's own 7 arms (census_v9.py --selftest)
    if os.path.exists(CENSUS_V9):
        p = subprocess.run([sys.executable, CENSUS_V9, '--selftest'],
                           capture_output=True)
        tail = p.stdout.decode('utf-8', 'replace').strip().splitlines()[-1:] or ['']
        arm('census_v9.py --selftest 7/7', p.returncode == 0, tail[0].strip())

    # 3. RECONCILIATION on the known-answer maps: my whole-document count and
    #    my per-string sum must both equal census_v9's published number, and
    #    the seven fields + other must add back up to it.  This is the arm that
    #    makes the per-field split trustworthy.
    known = {'血生.h3m': 47820, '八神俺修订版.h3m': 50492,
             '邪恶重现.h3m': 32083, '(Coop) Die Insel.h3m': 0}
    for f, want in known.items():
        p = os.path.join(MAPS, f)
        if not os.path.exists(p):
            print('  SKIP %-52s (no local corpus)' % f)
            continue
        rec = census_map(p)
        ok = (rec['st'] == 'ok' and rec['zh_total'] == want
              and rec['per_string_chars'] == want and rec['reconciles'])
        arm('reconcile %s' % f, ok,
            'doc=%s per-string=%s fields=%s other=%s (want %d)'
            % (rec.get('zh_total'), rec.get('per_string_chars'),
               rec.get('fields_sum'), rec.get('other_sum'), want))

    # 4. the scanner against documents json.loads CANNOT read: a // comment
    #    carrying a fake field, a /* */ block, an escaped quote and an escaped
    #    backslash.  A trap arm: if the scanner reads the comment, the fake
    #    "message" shows up and the count is wrong.
    fake = (b'{\n  // "message": "'
            + '中文中文中文'.encode('gbk')
            + b'"\n  /* "name": "'
            + '中文中文'.encode('gbk')
            + b'" */\n  "basic_info": {\n    "name": "'
            + '名字'.encode('gbk')
            + b'",\n    "description": "q\\"uo\\\\te"\n  },\n'
            b'  "quests": [ {"message": "' + '任务信息'.encode('gbk')
            + b'"}, {"message": ""} ]\n}\n')
    try:
        strings, comments, (doc, runs, mx) = scan_document(fake)
        fields = {}
        for _p, field, s, e, body in strings:
            fields.setdefault(field, []).append((s, e, count_zh(body)))
        msg = [c for _s, _e, (c, _r, _m) in fields.get('message', [])]
        nm = [c for _s, _e, (c, _r, _m) in fields.get('name', [])]
        cchars = sum(count_zh(fake[s_:e_])[0] for s_, e_ in comments)
        arm('scanner: comments are not data, escapes survive',
            sum(msg) == 4 and sum(nm) == 2 and doc == 16 and cchars == 10,
            'message=%s name=%s doc=%s comments=%s strings=%d'
            % (msg, nm, doc, cchars, len(strings)))
    except ScanError as e:
        arm('scanner: comments are not data, escapes survive', False, str(e))

    # 5. offsets are real: crop the document at a reported span and re-count.
    p = os.path.join(MAPS, '邪恶重现.h3m')
    if os.path.exists(p):
        raw = subprocess.run([H3MTXT, p, '/dev/stdout'], capture_output=True).stdout
        strings, _comments, (doc, _r, _m) = scan_document(raw)
        hit = None
        for _p, field, s, e, body in strings:
            if field == 'biography' and count_zh(body)[0] > 0:
                hit = (s, e, body)
                break
        if hit:
            s, e, body = hit
            cropped = raw[s:e]
            ok = (cropped[:1] == b'"' and cropped[-1:] == b'"'
                  and count_zh(cropped[1:-1])[0] == count_zh(body)[0] > 0)
            arm('byte offset [start,end) crops the same string', ok,
                '[%d,%d) %dB zh=%d' % (s, e, e - s, count_zh(body)[0]))
        else:
            arm('byte offset [start,end) crops the same string', False, 'no biography')

    print('  %d arm(s) run, %d failure(s)' % (ran, bad))
    return bad


# ---------------------------------------------------------------- sample
def sample_check(a):
    rows = json.load(open(a.todo, encoding='utf-8'))
    names = [r['f'] for r in rows]
    # deterministic spread across the list, always including its ends
    idx = sorted({0, len(names) - 1} |
                 {int(round(i * (len(names) - 1) / (a.n - 1))) for i in range(a.n)})
    picks = [names[i] for i in idx]
    out = []
    bad = 0
    for f in picks:
        src = os.path.join(a.maps, f)
        p = subprocess.run([sys.executable, CENSUS_V9, src], capture_output=True)
        v9 = json.loads(p.stdout.decode('utf-8', 'replace'))
        rec = json.load(open(os.path.join(a.out_dir, safe_name(f)), encoding='utf-8'))
        ok = (v9['zh'] == rec['zh_total'] and v9['runs'] == rec['runs_total']
              and rec['reconciles'])
        bad += not ok
        out.append({'file': f, 'v9_zh': v9['zh'], 'v9_runs': v9['runs'],
                    'mine_zh': rec['zh_total'], 'mine_runs': rec['runs_total'],
                    'fields_sum': rec['fields_sum'], 'other': rec['other_sum'],
                    'per_field': {k: [rec['fields'][k]['chars'],
                                      rec['fields'][k]['runs']] for k in FIELDS},
                    'ok': ok})
    print(json.dumps({'checked': len(out), 'bad': bad, 'rows': out},
                     ensure_ascii=False, indent=1))
    return 0 if bad == 0 else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd')
    b = sub.add_parser('build')
    b.add_argument('--todo', help='JSON list of {"f": ...} (the 508)')
    b.add_argument('--maps', default=MAPS)
    b.add_argument('--out-dir', required=True)
    b.add_argument('--jobs', type=int, default=16)
    s = sub.add_parser('selftest')
    s.add_argument('-v', action='store_true')
    c = sub.add_parser('sample-check')
    c.add_argument('--todo', required=True)
    c.add_argument('--maps', default=MAPS)
    c.add_argument('--out-dir', required=True)
    c.add_argument('--n', type=int, default=6)
    a = ap.parse_args(argv)
    if a.cmd == 'build':
        return build(a)
    if a.cmd == 'selftest':
        return 1 if selftest(a.v) else 0
    if a.cmd == 'sample-check':
        return sample_check(a)
    ap.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
