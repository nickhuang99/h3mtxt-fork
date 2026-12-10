#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小样本复现（完整版）：安史之乱.h3m 按 translated-508-v2 管线全字段翻译。

译文从 09:20 批崩溃件自身提取（等价于 translation-cache 命中），不调 API：
  extract -> 按 path 对齐 原/崩溃件 -> 构造 src->译文 cache
  -> 对每个 any(byte>=0x80) 的字段 splice(json_escape(译文))
  -> h3mtxt encode -> 比对产物 payload 是否逐字节 == 崩溃件 payload
若逐字节相同，则证明：崩溃件的字节 = 标准管线产物，长度字段全部由 h3mtxt
自动算对，不存在"长度字段算错"分支；崩溃根因不在字节长度字段。
"""
import sys, os, gzip, hashlib

PIPELINE = '/home/nick/workspace/h3m-i18n/translated-508-v2-recovered/translated-508-v2/pipeline'
sys.path.insert(0, PIPELINE)
import pipeline as P                      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/.Maps/安史之乱.h3m'
CRASH = '/home/nick/workspace/h3m-i18n/repair-queue-20261210/crashed-originals/安史之乱.h3m.crashed'
OUT = os.path.join(HERE, 'minimal-full-en.h3m')


def payload(path):
    b = open(path, 'rb').read()
    return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b


def strings_of(path):
    doc, rc, err = P.doc_of(path)
    assert rc == 0, (rc, err)
    return doc, P.collect(P.parse_doc(doc))


print('h3mtxt =', P.CAT.H3MTXT, 'md5 =', P.CAT.parser_md5())

doc, ol = strings_of(ORIG)
cdoc, cl = strings_of(CRASH)
cm = {tuple(p): b for p, f, s, e, b in cl}

# Build the translation exactly as cache. -- cache maps decoded source text to ascii
cache = {}
targets = []
for path, field, s, e, body in ol:
    if not any(b >= 0x80 for b in body):
        continue
    src_text = P.json_unescape(body)
    cb = cm.get(tuple(path))
    assert cb is not None, path
    dst_text = P.json_unescape(cb)
    assert all(ord(c) < 128 for c in dst_text), (path, dst_text)
    cache[src_text] = dst_text
    targets.append((s, e, body, src_text))
print('targets (any byte>=0x80) =', len(targets))
for _s, _e, body, t in targets:
    print('  %s -> %r' % (body.hex(' '), cache[t]))

# splice left-to-right (exact pipeline.process_one logic)
pieces, cur = [], 0
for s, e, body, t in targets:
    pieces.append(doc[cur:s])
    pieces.append(b'"' + P.json_escape(cache[t]) + b'"')
    cur = e
pieces.append(doc[cur:])
patched = b''.join(pieces)
print('patched doc bytes =', len(patched), 'orig doc bytes =', len(doc))

erc, etail = P.encode_doc(patched, OUT, tag='minimal-full')
print('encode rc =', erc, etail)
assert erc == 0

mine, crash = payload(OUT), payload(CRASH)
print('mine payload =', len(mine), 'crash payload =', len(crash))
print('PAYLOAD BYTE-IDENTICAL =', mine == crash)
print('mine md5   =', hashlib.md5(mine).hexdigest())
print('crash md5  =', hashlib.md5(crash).hexdigest())
if mine != crash:
    n = 0
    for i, (a, b) in enumerate(zip(mine, crash)):
        if a != b:
            print('first diff @ %d mine=%02x crash=%02x' % (i, a, b))
            n += 1
            if n >= 5:
                break

# length-field self-consistency: walk the whole payload as a generic sequence
# of [u32 len][bytes] is not possible without the schema, but we can assert that
# h3mtxt reads the product back with rc=0 and that re-encoding the read-back
# document reproduces the product byte-for-byte (pipeline G1_encode_stable).
rdoc, rrc, rerr = P.doc_of(OUT)
ctl = os.path.join(HERE, 'scratch', 'minimal-full.ctl.h3m')
crc, _ = P.encode_doc(rdoc, ctl, tag='minimal-full.ctl')
print('G1 readback rc =', rrc, ' re-encode rc =', crc)
print('G1 encode stable (doc equal) =', rdoc == P.doc_of(ctl)[0])
