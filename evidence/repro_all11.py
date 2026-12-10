#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 11 张崩溃件逐张验证：(崩溃件字节) == (标准管线用其自身译文重建的产物)。

对每张：原图 .Maps -> extract -> 按 path 对齐崩溃件译文 -> splice(json_escape)
-> h3mtxt(4a77b5dc) encode -> 比对 payload 逐字节。
全 11 张 byte-identical 即证明：整批都是同一条标准管线产物，长度字段由
h3mtxt writeString32 自动算对，没有任何"长度字段算错"的分支。
"""
import sys, os, gzip, hashlib, json

PIPELINE = '/home/nick/workspace/h3m-i18n/translated-508-v2-recovered/translated-508-v2/pipeline'
sys.path.insert(0, PIPELINE)
import pipeline as P                      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = '/home/nick/workspace/h3m-i18n/auto-filter-20261210/evidence/crash-evidence-manifest.json'
OUTDIR = os.path.join(HERE, 'repro-products')
os.makedirs(OUTDIR, exist_ok=True)


def payload(path):
    b = open(path, 'rb').read()
    return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b


def strings_of(path):
    doc, rc, err = P.doc_of(path)
    assert rc == 0, (rc, err)
    return doc, P.collect(P.parse_doc(doc))


rows = json.load(open(MANIFEST, encoding='utf-8'))
print('h3mtxt md5 =', P.CAT.parser_md5())
print('%-16s %8s %8s %10s %s' % ('stem', 'targets', 'origB', 'crashB', 'identical'))
all_ok = True
for r in rows:
    stem, op, cp = r['stem'], r['orig_path'], r['crash_path']
    doc, ol = strings_of(op)
    cdoc, cl = strings_of(cp)
    cm = {tuple(p): b for p, f, s, e, b in cl}
    cache, targets = {}, []
    ok = True
    for path, field, s, e, body in ol:
        if not any(b >= 0x80 for b in body):
            continue
        src_text = P.json_unescape(body)
        cb = cm.get(tuple(path))
        if cb is None:
            ok = False
            break
        dst_text = P.json_unescape(cb)
        if not all(ord(c) < 128 for c in dst_text):
            ok = False
            break
        cache[src_text] = dst_text
        targets.append((s, e, dst_text))
    if not ok:
        print('%-16s %8s %8s %10s %s' % (stem[:16], '-', '-', '-', 'PATH_MISMATCH'))
        all_ok = False
        continue
    pieces, cur = [], 0
    for s, e, t in targets:
        pieces.append(doc[cur:s])
        pieces.append(b'"' + P.json_escape(t) + b'"')
        cur = e
    pieces.append(doc[cur:])
    patched = b''.join(pieces)
    tag = 'repro-' + (stem.encode('utf-8').hex()[:16])
    out = os.path.join(OUTDIR, tag + '.h3m')
    erc, et = P.encode_doc(patched, out, tag=tag)
    if erc != 0:
        print('%-16s ENCODE_FAIL %s' % (stem[:16], et))
        all_ok = False
        continue
    mine, crash = payload(out), payload(cp)
    ident = (mine == crash)
    all_ok &= ident
    print('%-16s %8d %8d %10d %s' % (
        stem[:16], len(targets), len(payload(op)), len(crash),
        'YES' if ident else 'NO'))
    if not ident:
        i = next((i for i, (a, b) in enumerate(zip(mine, crash)) if a != b), -1)
        print('    first diff @ %d mine=%s crash=%s' % (
            i, mine[i:i+8].hex(' ') if i >= 0 else '-',
            crash[i:i+8].hex(' ') if i >= 0 else '-'))

print('\nALL_11_BYTE_IDENTICAL =', all_ok)
