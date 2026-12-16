#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""name_length_guard.py -- the 19-BYTE hard limit on hero-name fields.

WHY THIS EXISTS (measured, not assumed)
---------------------------------------
The HoMM3 **HD** engine copies a map's hero name (`players.*.starting_hero.name`)
into a **20-byte fixed buffer** that must hold the NUL terminator, so the usable
payload is **19 bytes** and a name of **20 bytes or more** overruns it and crashes
at `0x0045D613` / `0x0045D61D` (read of an address built out of the string body
itself: the `Kesh` / `hao ` fragments in the crash registers are 4-byte chunks
of the translated hero name "Lieutenant General Zhao Keshi").

TWO MEASURED TRIGGER CONDITIONS -- WHY THE LIMIT IS 19, NOT 20
-------------------------------------------------------------
The 12-13 measurement said "21+ crashes, 20 loads" (single-map Freeport ladder,
one map alone on the SINGLE SCENARIO list).  The 12-17 engine bisection (isolated
prefix, Xvfb :97) found a second condition: a map whose `starting_hero.name` is
exactly 20 bytes (`Mage of the Mountain`, `Shu Dan Qi Sheng Hui`, `Master of the
Forest`) NO_CRASH alone, but CRASHES when a partner translation map (Purge,
2e7c806a) is present on the list; the length ladder 8/12/16/19 -> NO_CRASH,
20 -> CRASH, 21 -> CRASH; content-independent.  Re-testing Freeport alone gave
19/20 -> NO_CRASH, 21 -> CRASH.  Both conditions are real and NOT unified by the
evidence to date: the single-map (Freeport) type crashes at 21, the paired
(12-17 An-island) type crashes at 20.  The strictest boundary that is SAFE under
BOTH conditions is **<= 19 bytes**; the guard therefore enforces 19 and the
status of the exact "20 bytes single-map" case is recorded in
devdoc/hero-name-20-byte-limit.md as an open question, not a claim of safety.

The unit is BYTES, not characters.  A CJK character is 2 bytes in GBK (and 3 in
UTF-8); a CP1251 Russian letter is 1 byte.  So `len(s)` in Python is the WRONG
instrument for a non-ASCII string -- this module measures `len(encoded bytes)`.

WHAT IS FORBIDDEN (two fake fixes this module exists to prevent)
---------------------------------------------------------------
A. TRUNCATION.  Cutting a name to 19 bytes yields half a word ("Dragon's La")
   and, worse, cutting a UTF-8 multi-byte sequence mid-character produces an
   illegal byte sequence -- a second crash source.  A too-long name is REFUSED
   and must be RE-TRANSLATED under the length budget, never sliced.
B. EXCLUSION.  Dropping the too-long maps from the delivery is not a fix: they
   are translatable with a shorter rendering.

USAGE
-----
    python3 name_length_guard.py scan <dir-or-map>...      # TSV: map/field/bytes/value
    python3 name_length_guard.py check <map.h3m>           # rc=0 clean, rc=2 violations

The scan is READ-ONLY: it runs h3mtxt <map> /dev/stdout and parses the JSON
document in memory.  Nothing is written anywhere.
"""
import json
import os
import subprocess
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'census'))
import catalog as CAT            # the byte-level JSONC scanner (string spans)

# ---------------------------------------------------------------- the limit
# The HD engine's buffer is 20 bytes INCLUDING the NUL terminator, so the payload
# boundary is `<= 19` bytes (measured 2026-12-17, isolated prefix .wine32-h3m-
# gate97: 8/12/16/19 bytes -> NO_CRASH, 20 -> CRASH, 21 -> CRASH; 11/11 crash
# maps that passed the old <=20 guard carried a starting_hero.name of exactly
# 20 bytes).  The earlier `<= 20` reading (12-13 single-map Freeport ladder: 21
# crashes, 20 loads) is the SECOND, weaker trigger condition (Freeport single-map
# type crashes at 21; paired-map type crashes at 20) -- the two are not unified
# yet, so the guard takes the strict bound both conditions satisfy and the
# devdoc (devdoc/hero-name-20-byte-limit.md) records both lines of evidence.
NAME_MAX_BYTES = int(os.environ.get('H3M_NAME_MAX_BYTES') or 19)
NAME_TERMINATOR_BYTES = int(os.environ.get('H3M_NAME_TERMINATOR_BYTES') or 0)

# The containers that reach the engine's 20-byte fixed buffer (19 usable bytes).
#
# MEASURED (evidence/container-vs-verdict.tsv, 507 delivered maps cross-tabbed
# against manifest.tsv's own `game_verified` verdict, which was produced by
# loading every map into the SINGLE SCENARIO list -- the exact stage that crashes
# at 0x0045D613):
#
#   container         PASS maps: max / >=21      CRASH-ISOLATED: max / >=21
#   starting_hero     20 / 0 of 485              37 / 16 of 22
#   heroes[]          36 / 9 of 485              37 / 17 of 22
#   custom_heroes[]   41 / 12 of 485             39 /  6 of 22
#   placeholder[]      0 / 0 of 485               0 /  0 of 22
#
# `starting_hero.name` is the ONE container with a one-directional discriminator:
# NO PASS map reaches 21 bytes, and 16 of the 22 CRASH maps do.  The other two
# containers carry 36- and 41-byte values in maps that load perfectly, so the
# fixed buffer does NOT back them: enforcing there would refuse 21 delivered
# maps that the engine demonstrably accepts, which is a rule nobody could obey.
# They are therefore reported, never enforced -- see HERO_NAME_FREE_PARENTS.
HERO_NAME_PARENTS = ('starting_hero',)

# Containers that hold hero names but are measured NOT to be the fixed buffer.
# They are still scanned (a caller may read the count) and a future HD build that
# copies them too would make this list the thing to re-measure -- not a claim to
# carry forward unmeasured.
HERO_NAME_FREE_PARENTS = ('heroes', 'custom_heroes', 'placeholder_heroes')


class NameTooLong(Exception):
    """A hero-name field exceeds the engine's fixed buffer."""

    def __init__(self, violations, label=''):
        self.violations = violations
        self.label = label
        Exception.__init__(self, self.render())

    def render(self):
        lines = ['REFUSED: %d hero-name field(s) exceed %d byte(s) in %s'
                 % (len(self.violations), NAME_MAX_BYTES, self.label or '<doc>')]
        for v in self.violations:
            lines.append('  %s  field=%s  bytes=%d  value=%r'
                         % (v['map'], v['field'], v['bytes'], v['value']))
        lines.append('  A hero name must be RE-TRANSLATED under the %d-byte budget;'
                     % NAME_MAX_BYTES)
        lines.append('  truncating it or dropping the map is not a fix.')
        return '\n'.join(lines)


def _segments(path):
    """A walk path -> its decoded object keys / list indices, in order."""
    out = []
    for p in path:
        out.append(p.decode('ascii', 'replace') if isinstance(p, bytes) else p)
    return out


def hero_name_strings(strings, parents=None):
    """Hero-name rows, for the containers in `parents` (default: enforced set)."""
    return _hero_rows(strings, parents or HERO_NAME_PARENTS)


def all_hero_name_strings(strings):
    """Every hero-name row, enforced containers AND report-only ones."""
    return _hero_rows(strings, HERO_NAME_PARENTS + HERO_NAME_FREE_PARENTS)


def _hero_rows(strings, parents):
    """[catalog walk row] -> only the rows that reach the engine's fixed buffer.

    A row qualifies when its LAST key is `name` AND the nearest PRECEDING OBJECT
    KEY is one of HERO_NAME_PARENTS.  List indices between the two are SKIPPED:
    `players.red.heroes[0].name` has the path (…, 'heroes', 0, 'name'), so a
    test that looked only at the second-to-last segment would miss every
    `heroes[]` / `custom_heroes[]` entry -- measured: it did, on the first run of
    this gate, and the regression test `test_heroes_and_custom_heroes_are_checked`
    is what caught it.

    Matching on the PATH (not on a substring of the whole document) is what keeps
    `basic_info.name` and a quest's `name` out of the hero-name set: those are
    String32 fields with no fixed 20-byte buffer, and they are allowed to be long.
    """
    out = []
    for path, field, start, end, body in strings:
        segs = _segments(path)
        if len(segs) < 2 or segs[-1] != 'name':
            continue
        parent = None
        for seg in reversed(segs[:-1]):
            if isinstance(seg, int):
                continue            # a list index: the key we want is above it
            parent = seg
            break
        if parent not in parents:
            continue
        out.append((segs, start, end, body))
    return out


def body_bytes(body):
    """The string's JSON body -> the bytes h3mtxt will write into the .h3m.

    h3mtxt escapes `\\` `"` `\\n` `\\r` `\\t` and control characters; everything
    else (including raw >=0x80 bytes, which this binary emits verbatim) passes
    through.  So the ON-DISK byte length is the body length after undoing those
    escapes -- NOT the value's decoded character count.  Getting this wrong is
    the classic off-by-a-factor-of-two on a CJK name.
    """
    out = bytearray()
    i, n = 0, len(body)
    esc = {ord('n'): 0x0a, ord('r'): 0x0d, ord('t'): 0x09, ord('"'): 0x22,
           ord('\\'): 0x5c, ord('/'): 0x2f, ord('b'): 0x08, ord('f'): 0x0c}
    while i < n:
        c = body[i]
        if c == 0x5c and i + 1 < n:
            nx = body[i + 1]
            if nx == ord('u') and i + 6 <= n:
                try:
                    cp = int(body[i + 2:i + 6].decode('ascii'), 16)
                except ValueError:
                    out.append(c)
                    i += 1
                    continue
                # A \uXXXX escape is one JSON CHARACTER; its on-disk size is the
                # size of its encoding.  h3mtxt writes code-points < 256 as one
                # byte and the rest as UTF-8.
                if cp < 0x100:
                    out.append(cp)
                else:
                    out.extend(chr(cp).encode('utf-8'))
                i += 6
                continue
            ch = esc.get(nx)
            if ch is not None:
                out.append(ch)
                i += 2
                continue
            out.append(c)
            i += 1
            continue
        out.append(c)
        i += 1
    return bytes(out)


def _preview(raw):
    """Raw bytes -> a printable preview (GBK first, latin-1 as the fallback)."""
    try:
        return raw.decode('gbk')
    except UnicodeDecodeError:
        return raw.decode('latin-1')


def measure(doc_bytes, label='', limit=None):
    """(doc_bytes, label) -> every over-budget hero name, tagged with its scope.

    `scope` is `enforced` for HERO_NAME_PARENTS (the container the engine's
    fixed buffer actually backs -- measured) and `report-only` for
    HERO_NAME_FREE_PARENTS (containers whose long values appear in maps that
    load fine).  ONE walk returns both, so a caller cannot see the enforced set
    without also seeing what it deliberately did not enforce.
    """
    limit = NAME_MAX_BYTES if limit is None else limit
    strings, _, _ = CAT.scan_document(doc_bytes)
    out = []
    for segs, start, end, body in all_hero_name_strings(strings):
        raw = body_bytes(body)
        if len(raw) <= limit - NAME_TERMINATOR_BYTES:
            continue
        parent = _container(segs)
        out.append({'map': label, 'field': '.'.join(str(x) for x in segs),
                    'bytes': len(raw), 'value': _preview(raw),
                    'scope': ('enforced' if parent in HERO_NAME_PARENTS
                              else 'report-only'),
                    'start': start, 'end': end})
    return out


def _container(segs):
    for seg in reversed(segs[:-1]):
        if isinstance(seg, int):
            continue
        return seg
    return ''


def check_document(doc_bytes, label='', limit=None):
    """(doc_bytes, label) -> the ENFORCED violations only ([] when clean).

    `violation` = {'map', 'field', 'bytes', 'value', 'scope'}.  `field` is the
    walk path with list indices, e.g. `players.blue.starting_hero.name` -- enough
    for a reader to find it in h3mtxt's JSON without re-running the scan.
    """
    return [v for v in measure(doc_bytes, label, limit)
            if v['scope'] == 'enforced']


def enforce(doc_bytes, label='', limit=None):
    """The writeback gate: raise NameTooLong instead of writing a long name."""
    bad = check_document(doc_bytes, label, limit)
    if bad:
        raise NameTooLong(bad, label)


# ---------------------------------------------------------------- CLI / scan
def _one(job):
    """One map -> (label, [(field, bytes, value)...] or an error string)."""
    path, limit = job
    label = os.path.basename(path)
    try:
        blob = open(path, 'rb').read()
    except OSError as e:
        return label, [], 'read:' + str(e)[:120]
    p = subprocess.run([CAT.H3MTXT, path, '/dev/stdout'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        tail = (p.stderr.decode('utf-8', 'replace').strip().splitlines() or [''])[-1][:160]
        return label, [], 'parser:%s (rc=%d, %d bytes)' % (tail, p.returncode, len(blob))
    try:
        rows = measure(p.stdout, label, limit)
    except CAT.ScanError as e:
        return label, [], 'scan:' + str(e)[:120]
    return label, rows, ''


def _expand(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for n in sorted(os.listdir(p)):
                if n.lower().endswith('.h3m'):
                    out.append(os.path.join(p, n))
        else:
            out.append(p)
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    cmd = argv.pop(0)
    limit = NAME_MAX_BYTES
    if '--max-bytes' in argv:
        i = argv.index('--max-bytes')
        limit = int(argv[i + 1])
        del argv[i:i + 2]
    paths = _expand(argv)
    if not paths:
        print('no .h3m given', file=sys.stderr)
        return 64
    jobs = [(p, limit) for p in paths]
    workers = min(16, len(jobs) or 1)
    with Pool(workers) as pool:
        results = pool.map(_one, jobs, chunksize=1)
    if cmd == 'check':
        bad_total = 0
        for label, rows, err in results:
            if err:
                print('ERROR %s   %s' % (label, err), file=sys.stderr)
                bad_total += 1
                continue
            for v in rows:
                if v['scope'] != 'enforced':
                    continue
                bad_total += 1
                print('%s\t%s\t%d\t%r' % (label, v['field'], v['bytes'], v['value']))
        if bad_total:
            print('REFUSED: %d hero-name field(s) exceed %d byte(s)'
                  % (bad_total, limit), file=sys.stderr)
            return 2
        print('OK: %d map(s), every starting_hero name <= %d byte(s)'
              % (len(results), limit))
        return 0
    if cmd != 'scan':
        print('unknown command %r' % cmd, file=sys.stderr)
        return 64
    # scan: TSV header + every violation + a summary on stderr.
    # The default lists the ENFORCED container only (the one the engine's fixed
    # buffer backs); `--all` adds the report-only containers, each row carrying
    # its `scope` so a reader can never mistake one set for the other.
    show_all = '--all' in argv
    print('map\tfield\tbytes\tscope\tvalue')
    nviol, nerr = 0, 0
    for label, rows, err in results:
        if err:
            print('#ERROR\t%s\t%s' % (label, err), file=sys.stderr)
            nerr += 1
            continue
        for v in rows:
            if not show_all and v['scope'] != 'enforced':
                continue
            print('%s\t%s\t%d\t%s\t%s'
                  % (label, v['field'], v['bytes'], v['scope'], v['value']))
            nviol += 1
    print('scanned %d map(s); %d hero-name field(s) > %d byte(s); %d unreadable map(s)'
          % (len(results), nviol, limit, nerr), file=sys.stderr)
    return 0 if nviol == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
