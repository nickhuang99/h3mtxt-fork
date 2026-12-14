#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression test: a map whose SOURCE name is in another script still gets an
ASCII product name, spelled from its own translated title.

The defect this closes (measured on the 2026-12-13 delivery, 508 maps):
`Кладбище драконов.h3m` landed under its Cyrillic source name while the map
itself said "Dragon's Lair" -- because `ascii_stem()` had nothing to spell and
returned the opaque `zh-<md5[:8]>` handle, and `process_one()` never asked the
document what it was called.

Run with no arguments.  It writes nothing outside a temporary directory and
never touches a delivery directory:

    python3 test_title_naming.py        # exit 0 = all checks pass
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, os.pardir, 'census'))
import pipeline as P

CYRILLIC = 'Кладбище драконов.h3m'


def main():
    fails = []

    def check(cond, what):
        print('%-4s %s' % ('ok' if cond else 'FAIL', what))
        if not cond:
            fails.append(what)

    # ---- 1. the minimal reproduction: Cyrillic source name + English title
    stem = P.product_stem(CYRILLIC, 'c881853737f02e3c1460fe0cc48bef9d',
                          "Dragon's Lair")
    check(stem == "Dragon's Lair",
          'cyrillic source name + english title -> %r' % stem)
    check(all(ord(c) < 128 for c in stem), 'that stem is pure ASCII')
    check(stem != P.ascii_stem(CYRILLIC, 'c881853737f02e3c1460fe0cc48bef9d'),
          'and it is NOT the opaque md5 handle %r that ascii_stem gives'
          % P.ascii_stem(CYRILLIC, 'c8'))

    # every one of the nine delivered cases, from the maps' own titles
    cases = {
        'Заря Халифата.h3m': 'Zarya Halifata',
        'Кладбище драконов.h3m': "Dragon's Lair",
        'Лунный Мотылёк.h3m': 'Lunar Moth',          # braces dropped
        'Мир Архангелов.h3m': 'Might of the Archangels',
        'Нити Судьбы. Часть III.h3m': 'In the Name of Fate. Part III',
        'Нити Судьбы. Часть IV.h3m': 'Initiation of Fate IV part',
        'Сглаз дракона.h3m': "The dragon's eye",     # trailing '.' dropped
        'Собрание магов.h3m': 'MAGIC DUEL',
        'приключения lu4kycat.h3m': "lu4kycat's adventures",
    }
    for name, want in cases.items():
        got = P.product_stem(name, 'deadbeefdeadbeef', want)
        check(got == want, '%r -> %r (want %r)' % (name, got, want))

    # ---- 2. an ASCII source name is NOT renamed: a title never overrides it,
    #         or every already-delivered product would be orphaned
    check(P.product_stem('100 eves haboru.h3m', 'x', 'Something Else')
          == P.ascii_stem('100 eves haboru.h3m', 'x'),
          'ascii source name keeps ascii_stem spelling even with a title')
    a = P.product_stem("At Death's Door.h3m", '0b7cd5ad4e94213b60a87532bc774a0e',
                       'ignored')
    b = P.product_stem('At Death`s Door.h3m', 'bd17e62e2b69bd22b7abba60108c2dbc',
                       'ignored')
    check(a != b, 'the sibling change stays intact: %r vs %r' % (a, b))

    # ---- 3. no title at all -> today's behaviour, never a crash or an empty
    fb = P.product_stem(CYRILLIC, 'c881853737f02e3c1460fe0cc48bef9d', None)
    check(fb == P.ascii_stem(CYRILLIC, 'c881853737f02e3c1460fe0cc48bef9d'),
          'absent title falls back to the md5 handle: %r' % fb)
    check(P.product_stem(CYRILLIC, 'c8818537', '') == 'zh-c8818537',
          'empty title falls back too')

    # ---- 4. the slug is ASCII for EVERY non-ASCII input, not just Cyrillic
    for title in ['魔咒 终极版', 'Árvíztűrő tükörfúrógép', 'Ærøskøbing',
                  'Đại Việt', '日本語のタイトル', 'a\u00a0b', '…']:
        s = P.title_slug(title, 'deadbeef')
        check(all(ord(c) < 128 for c in s),
              'slug(%r) is ASCII: %r' % (title, s))
        check(s != '', 'slug(%r) is never empty: %r' % (title, s))

    # length is bounded, and a truncated slug keeps no dangling separator
    long_slug = P.title_slug('word ' * 80, 'deadbeef')
    check(len(long_slug) <= P.TITLE_SLUG_STEM_MAX,
          'a long title is bounded to %d chars (got %d)'
          % (P.TITLE_SLUG_STEM_MAX, len(long_slug)))
    check(not long_slug.endswith((' ', '.', '_', '-', "'")),
          'a truncated slug carries no dangling separator: %r' % long_slug)

    # ---- 5. map_title reads the title the PRODUCT carries, and reads it
    #         correctly: catalog's string node keeps the span INCLUDING quotes,
    #         so slicing the document with it would return '"Dragon\'s Lair"'.
    doc = (b'{\n "format": 28,\n "basic_info": {\n'
           b'  "is_playable": 1,\n  "name": "Dragon\'s Lair",\n'
           b'  "description": "x"\n }\n}\n')
    check(P.map_title(doc) == "Dragon's Lair",
          'map_title strips the quotes: %r' % P.map_title(doc))
    check(P.map_title(b'{"format": 28}') is None,
          'a document with no title returns None, not an exception')
    check(P.map_title(b'not json at all') is None,
          'an unparsable document returns None, not an exception')

    # ---- 6. the delivery-directory leg: a name that is final is left alone,
    #         and a target already holding DIFFERENT bytes is refused.
    box = tempfile.mkdtemp(prefix='titlename-')
    open(os.path.join(box, 'Plain.h3m'), 'wb').write(b'PLAIN')
    open(os.path.join(box, 'Кладбище.h3m'), 'wb').write(b'CYR')
    sys.path.insert(0, HERE)
    import normalize_delivery_names as N
    planned, skipped = N.plan(box, [], want_all=True)
    names = [p['old'] for p in planned]
    check('Plain.h3m' not in names, 'an ASCII name is not planned for renaming')
    check(names == ['Кладбище.h3m'],
          'only the non-ASCII name is planned: %r' % (names,))
    # the target this plan would take already holds DIFFERENT bytes: the plan
    # must drop it and say why, never overwrite
    tgt = os.path.join(box, planned[0]['new'])
    open(tgt, 'wb').write(b'OTHER-BYTES')
    planned2, skipped2 = N.plan(box, [], want_all=True)
    check(not planned2, 'a target holding DIFFERENT bytes is not planned: %r'
          % (planned2,))
    check(any(w.startswith('target') for _n, w in skipped2),
          'and the refusal says why: %r' % (skipped2,))
    check(open(tgt, 'rb').read() == b'OTHER-BYTES',
          'the refused target was NOT overwritten')

    # a free target IS planned, and the plan carries the bytes it will verify
    open(os.path.join(box, 'Мир.h3m'), 'wb').write(b'MIR')
    planned2, _ = N.plan(box, [], want_all=True)
    mir = [p for p in planned2 if p['old'] == 'Мир.h3m']
    check(len(mir) == 1, 'a free target is planned: %r' % (planned2,))
    check(mir and mir[0]['md5'] == __import__('hashlib').md5(b'MIR').hexdigest(),
          'the plan records the bytes it will verify after the rename')

    print('\n%d check(s) failed' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
