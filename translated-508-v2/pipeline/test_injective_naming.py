#!/usr/bin/env python3
"""Regression test for the two defects this change closes.

Run it with no arguments (it creates its own temporary directories, so it
writes nothing into the batch and never touches the game directory):

    python3 test_injective_naming.py          # exit 0 = all checks pass

1. ascii_stem() is INJECTIVE on the pairs the old lossy fold merged:
   "At Death's Door.h3m" vs "At Death`s Door.h3m" (apostrophe vs backtick) and
   "100 eves haboru.h3m" vs "100_eves_haboru.h3m" (space vs underscore).
   The old rule gave ONE name for each pair, so the second write replaced the
   first and the apostrophe version's product (md5 0b7cd5ad..) never existed.

2. place_product() REFUSES TO OVERWRITE a target whose bytes differ: the
   existing file keeps its bytes, the new product lands under a
   content-addressed name, and re-running the same product a second time
   reuses the file instead of growing a copy.
"""
import hashlib
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# pipeline.py imports the catalog scanner at module load; it lives in the
# sibling census/ directory in every checkout of this tree.
sys.path.insert(0, os.path.join(HERE, os.pardir, 'census'))
import pipeline as P


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    fails = []

    def check(cond, what):
        print('%-4s %s' % ('ok' if cond else 'FAIL', what))
        if not cond:
            fails.append(what)

    # ---- 1. injectivity of the name map
    a = P.ascii_stem("At Death's Door.h3m", '0b7cd5ad4e94213b60a87532bc774a0e')
    b = P.ascii_stem('At Death`s Door.h3m', 'bd17e62e2b69bd22b7abba60108c2dbc')
    check(a != b, 'apostrophe vs backtick differ: %r vs %r' % (a, b))
    check(a == 'At_Death~27s_Door', 'apostrophe stem is At_Death~27s_Door (got %r)' % a)
    check(b == 'At_Death~60s_Door', 'backtick stem is At_Death~60s_Door (got %r)' % b)

    c = P.ascii_stem('100 eves haboru.h3m', 'x')
    d = P.ascii_stem('100_eves_haboru.h3m', 'x')
    check(c != d, 'space vs underscore differ: %r vs %r' % (c, d))
    check(c == '100_eves_haboru', 'space-derived name keeps its old spelling')

    # a name the old rule never touched must keep its old spelling, or every
    # already-delivered product would be orphaned
    check(P.ascii_stem('America.h3m', 'x') == 'America', 'plain name unchanged')
    check(P.ascii_stem('war3.h3m', 'x') == 'war3', 'digits+dot unchanged')
    check(P.ascii_stem('   .h3m', 'x') == '___', 'all-space stem is not empty')
    check(P.ascii_stem(' .h3m', 'x') == '_', 'single-space stem is not empty')

    # decode-ability: every escape is ~ + 2 hex digits and '~' itself is
    # escaped, so the encoding is uniquely decodable (that IS injectivity)
    import re as _re
    esc = P.ascii_stem('a~b(c),d&e!f.h3m', 'x')
    check('~7e' in esc, "'~' in the source is escaped: %r" % esc)
    check(all(len(m) == 3 for m in _re.findall(r'~..', esc)),
          'every escape is exactly 3 chars: %r' % esc)

    # ---- 2. the write guard
    box = tempfile.mkdtemp(prefix='nameguard-')
    first = os.path.join(box, 'T-en.h3m')
    open(first, 'wb').write(b'OLD-CONTENT')
    tmp = os.path.join(box, 'tmp1.h3m')
    open(tmp, 'wb').write(b'NEW-CONTENT')
    path, name, renamed_from, identical = P.place_product(tmp, 'T', box)
    check(open(os.path.join(box, 'T-en.h3m'), 'rb').read() == b'OLD-CONTENT',
          'existing T-en.h3m was NOT overwritten')
    check(renamed_from == 'T-en.h3m' and not identical,
          'guard reported the rename (%r)' % (renamed_from,))
    check(name == 'T-%s-en.h3m' % md5(b'NEW-CONTENT')[:8],
          'new product took a content-addressed name (%r)' % name)
    check(open(path, 'rb').read() == b'NEW-CONTENT', 'new bytes are on disk')
    check(not os.path.exists(tmp), 'the temporary product was moved, not copied')

    # same product again: reuse, no second copy
    tmp2 = os.path.join(box, 'tmp2.h3m')
    open(tmp2, 'wb').write(b'NEW-CONTENT')
    path2, name2, rf2, id2 = P.place_product(tmp2, 'T', box)
    check(path2 == path and id2, 'identical product is reused, not rewritten')
    check(rf2 == 'T-en.h3m',
          'the reuse is still reported as name-taken (%r)' % (rf2,))
    check(not os.path.exists(tmp2), 'the reused temporary file was removed')
    check(sorted(f for f in os.listdir(box) if f.endswith('.h3m'))
          == ['T-%s-en.h3m' % md5(b'NEW-CONTENT')[:8], 'T-en.h3m'],
          'the directory holds exactly the old name + the new one: %s'
          % sorted(os.listdir(box)))

    # a free name is taken plainly
    tmp3 = os.path.join(box, 'tmp3.h3m')
    open(tmp3, 'wb').write(b'THIRD')
    check(P.place_product(tmp3, 'U', box)[1] == 'U-en.h3m', 'free name is used')

    print('\n%d check(s) failed' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
