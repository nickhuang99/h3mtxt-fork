#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression test for the 20-byte hero-name limit (Rule: every fix ships a
minimal repro).

RED -> GREEN is the shape: `test_21_byte_name_is_refused` FAILS without the gate
(the writeback path would have accepted the value) and PASSES with it, and
`test_20_byte_name_passes` pins the boundary one byte below so a gate that
refuses everything cannot pass this file.

Run:  python3 -m pytest test_name_length_guard.py -q      (or: python3 test_name_length_guard.py)
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'census'))
import name_length_guard as G


NAME_4_CJK = '白眉鹰王'          # 4 characters / 8 GBK bytes


def doc(hero_name):
    """A minimal h3mtxt-shaped document carrying ONE hero name.

    The scanner works on the emitted JSONC bytes, so a hand-built document is
    the smallest sample that exercises the real code path -- no .h3m, no
    h3mtxt subprocess, no fixture file on disk.
    """
    body = json.dumps({'players': {'red': {'starting_hero': {'type': 1,
                                                             'name': hero_name}}}})
    return body.encode('ascii')


class NameLengthGate(unittest.TestCase):
    # ---- RED: the value the delivered corpus actually carried -------------
    def test_21_byte_name_is_refused(self):
        """21 bytes is the measured crash boundary: it MUST be refused."""
        value = 'Sui Zha Long Xi Qiong'          # the real Freeport value
        self.assertEqual(len(value.encode('ascii')), 21)
        bad = G.check_document(doc(value), 'Freeport.h3m')
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]['bytes'], 21)
        self.assertEqual(bad[0]['field'], 'players.red.starting_hero.name')
        with self.assertRaises(G.NameTooLong) as ctx:
            G.enforce(doc(value), 'Freeport.h3m')
        self.assertIn('Freeport.h3m', ctx.exception.render())
        self.assertIn('players.red.starting_hero.name', ctx.exception.render())

    # ---- GREEN: one byte below the boundary must pass ---------------------
    def test_20_byte_name_passes(self):
        value = 'X' * 20
        self.assertEqual(G.check_document(doc(value), 'ok.h3m'), [])
        G.enforce(doc(value), 'ok.h3m')          # must not raise

    # ---- the unit is BYTES, not characters -------------------------------
    def test_multibyte_name_is_measured_in_bytes(self):
        """A CJK name's on-disk length is its GBK byte count, not `len(str)`.

        `len('白眉鹰王')` is 4; its GBK body is 8 bytes.  A gate built on the
        character count waves an 11-character/22-byte name through, which is
        exactly the delivered defect this module exists to catch.
        """
        raw = NAME_4_CJK.encode('gbk')
        self.assertEqual(len(raw), 8)
        # `body` is what the scanner hands over: the bytes BETWEEN the quotes.
        self.assertEqual(len(G.body_bytes(raw)), 8)
        raw2 = (NAME_4_CJK * 3).encode('gbk')     # 12 chars / 24 bytes
        measured = len(G.body_bytes(raw2))
        self.assertEqual(measured, 24)
        self.assertGreater(measured, G.NAME_MAX_BYTES)
        # A hand-built document carrying that body is REFUSED by byte count.
        body = (b'{"players":{"red":{"starting_hero":{"name":"'
                + raw2 + b'"}}}}')
        self.assertEqual(len(G.check_document(body, 'zh.h3m')), 1)

    def test_escaped_body_is_measured_after_unescaping(self):
        """`\\n` is ONE byte on disk, not two -- an escape-blind count overshoots."""
        self.assertEqual(G.body_bytes(rb'a\nb'), b'a\nb')
        self.assertEqual(len(G.body_bytes(rb'ab')), 2)

    # ---- SCOPE: a long NON-hero name is not this gate's business ---------
    def test_map_title_is_not_a_hero_name(self):
        body = json.dumps({'basic_info': {'name': 'A Very Long Map Title '
                                                 'That Is Perfectly Legal'}})
        self.assertEqual(G.check_document(body.encode(), 't.h3m'), [])

    def test_quest_name_is_not_a_hero_name(self):
        body = json.dumps({'quests': [{'name': 'A quest with a long name here'}]})
        self.assertEqual(G.check_document(body.encode(), 'q.h3m'), [])

    # ---- SCOPE is MEASURED: `heroes[]`/`custom_heroes[]` are report-only ----
    def test_heroes_and_custom_heroes_are_reported_not_enforced(self):
        """A long name in `heroes[]` is REPORTED and NOT refused.

        MEASURED (evidence/container-vs-verdict.tsv): 9 PASS maps carry a
        `heroes[].name` of 21+ bytes and 12 PASS maps carry a
        `custom_heroes[].name` of 21+ bytes, up to 41 -- so the 20-byte buffer
        does not back them.  Refusing there would reject maps the engine loads.
        """
        for key in ('heroes', 'custom_heroes', 'placeholder_heroes'):
            body = json.dumps({'players': {'red': {key: [
                {'type': 1, 'name': 'Twenty One Byte Names!!'}]}}})
            self.assertEqual(G.check_document(body.encode(), 'c.h3m'), [], key)
            got = G.measure(body.encode(), 'c.h3m')
            self.assertEqual(len(got), 1, key)
            self.assertEqual(got[0]['scope'], 'report-only')
            self.assertIn(key, got[0]['field'])

    def test_starting_hero_is_the_enforced_container(self):
        body = json.dumps({'players': {'red': {'starting_hero': {
            'type': 1, 'name': 'Twenty One Byte Names!!'}}}})
        got = G.measure(body.encode(), 'c.h3m')
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]['scope'], 'enforced')
        self.assertIn('starting_hero', got[0]['field'])

    # ---- the boundary is <= 20, and the message says what to DO ----------
    def test_refusal_text_names_the_remedy(self):
        with self.assertRaises(G.NameTooLong) as ctx:
            G.enforce(doc('Y' * 21), 'm.h3m')
        text = ctx.exception.render()
        self.assertIn('RE-TRANSLATED', text)
        self.assertIn('truncating', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
