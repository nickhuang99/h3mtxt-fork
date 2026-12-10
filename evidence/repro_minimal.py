#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小样本复现：安史之乱.h3m（内部 name 是唯一变化字段）按 translated-508-v2
管线走一遍 extract -> json_unescape -> translate(强制) -> json_escape -> splice
-> h3mtxt encode，然后：
  (A) 比对产物 payload 是否逐字节 == 09:20 批崩溃件 payload；
  (B) 校验 name 长度字段原/产物值是否正确。
只读游戏目录；所有写入落在本 worktree 的 evidence/ 下。
"""
import sys, os, gzip, hashlib

PIPELINE = '/home/nick/workspace/h3m-i18n/translated-508-v2-recovered/translated-508-v2/pipeline'
sys.path.insert(0, PIPELINE)
import pipeline as P                      # noqa: E402  (imports catalog as P.CAT)

ORIG = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/.Maps/安史之乱.h3m'
CRASH = '/home/nick/workspace/h3m-i18n/repair-queue-20261210/crashed-originals/安史之乱.h3m.crashed'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   'minimal-name-en.h3m')


def payload(path):
    b = open(path, 'rb').read()
    return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b


def u32_at(blob, off):
    return int.from_bytes(blob[off:off + 4], 'little')


print('h3mtxt =', P.CAT.H3MTXT, 'md5 =', P.CAT.parser_md5())

# ---- leg 1: extract (same as pipeline.process_one -> doc_of/parse_doc/collect)
doc, rc, err = P.doc_of(ORIG)
assert rc == 0, (rc, err)
root = P.parse_doc(doc)
strings = P.collect(root)
name_hits = [(s, e, b) for path, f, s, e, b in strings
             if f == 'name' and b'basic_info' in b' '.join(
                 p for p in path if isinstance(p, bytes))]
if not name_hits:
    # fallback: path[0] is the top-level key
    name_hits = [(s, e, b) for path, f, s, e, b in strings
                 if f == 'name' and path and path[0] == b'basic_info']
assert len(name_hits) == 1, name_hits[:3]
s, e, body = name_hits[0]
src_text = P.json_unescape(body)
print('name json body raw bytes =', body.hex(' '))
print('name decoded text        =', repr(src_text))

# ---- leg 2: "translate" (forced to the known 09:20 translation, no API call)
trans_text = 'An Lushan Rebellion'

# ---- leg 3: escape (same function as pipeline.json_escape)
esc = P.json_escape(trans_text)
print('name translated ascii    =', repr(trans_text), 'len =', len(trans_text))
print('name escaped json bytes  =', esc.hex(' '))

# ---- leg 4: splice (same left-to-right assembly as pipeline.process_one)
patched = doc[:s] + b'"' + esc + b'"' + doc[e:]
print('patched doc bytes        =', len(patched), 'orig doc bytes =', len(doc))

# ---- leg 5: encode (same pipeline.encode_doc)
erc, etail = P.encode_doc(patched, OUT, tag='minimal')
print('encode rc                =', erc, etail)
assert erc == 0

# ---- (A) byte-exact comparison of decompressed payloads
mine = payload(OUT)
crash = payload(CRASH)
print('mine payload bytes       =', len(mine))
print('crash payload bytes      =', len(crash))
print('PAYLOAD BYTE-IDENTICAL   =', mine == crash)
print('mine payload md5         =', hashlib.md5(mine).hexdigest())
print('crash payload md5        =', hashlib.md5(crash).hexdigest())
if mine != crash:
    for i, (a, b) in enumerate(zip(mine, crash)):
        if a != b:
            print('first differing payload offset =', i,
                  'mine =', hex(a), 'crash =', hex(b))
            break

# ---- (B) the length field: original 8 (GBK 4 chars) -> 19 (ASCII 19 chars)
# basic_info.name length prefix sits at payload offset 8 (after format u32 at 0,
# is_playable byte at 4, map_size u32 at 5, has_two_levels byte at 9 -> actually
# re-derive by locating the body position in the payload).
orig_pl = payload(ORIG)
print('ORIG name length field   =', u32_at(orig_pl, 8),
      '(GBK bytes:', body.hex(' '), '=', len(body), 'bytes)')
print('MINE name length field   =', u32_at(mine, 8),
      '(ASCII bytes:', esc.hex(' '), '=', len(esc), 'bytes)')

# ---- (C) h3mtxt readback of the reproduced product is clean
rdoc, rrc, rerr = P.doc_of(OUT)
print('reproduced product readback rc =', rrc, rerr)
