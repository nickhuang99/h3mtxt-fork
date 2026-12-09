#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单图重翻 + 诚实自检（Gantasillusion.h3m）。

pristine 中文源图 -> h3mtxt JSON -> 把全部非 ASCII 字符串译成 ASCII 英文
-> splice 回 JSON -> h3mtxt 写回译件到 epic 指定落点 -> 三道结构门自检。

字节级原语复用已验证的 508 图管线（catalog.py + pipeline.py），不按偏移
硬改字节；长度/偏移全部由 h3mtxt 重算。只读取证，绝不写游戏 Maps 目录，
绝不碰 .Maps 备份，绝不 kill 任何 wine 进程。

结果以 JSON 打印到 stdout，并落到 GOPI_TASK_REPORT_PATH 同目录的
gant-repair-result.json，供 task-report 直接引用原始读数。
"""
import hashlib
import json
import os
import subprocess
import sys
import time

GROUND = os.path.dirname(os.path.abspath(__file__))
RP = os.environ.get('GOPI_TASK_REPORT_PATH', '')
EV = os.path.dirname(os.path.abspath(RP)) if RP else os.path.join(GROUND, 'evidence')
SCRATCH = os.path.join(EV, 'scratch')
os.makedirs(SCRATCH, exist_ok=True)
H3MTXT = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
EXPECTED_H3MTXT_MD5 = '4a77b5dc58bd9d33d338c6deff85716e'
os.environ['H3MTXT'] = H3MTXT
PIPE_DIR = '/home/nick/workspace/h3m-i18n/translated-508-v2-recovered/translated-508-v2/pipeline'
sys.path.insert(0, PIPE_DIR)
import pipeline as P            # noqa: E402
P.SCRATCH = SCRATCH             # 让 pipeline.encode_doc 的 temp 落在我的证据目录
CAT = P.CAT
# ---- pristine 中文源图（batch-003 manifest 记录的权威源 md5）----
SRC = '/home/nick/workspace/h3m-i18n/game-maps-preclean-backup-20261205/Gantasillusion.h3m'
SRC_MD5 = '0b4a72d1614af618c7d5e9f6ac77642f'
# ---- epic 指定的交付落点（独立目录，不装回游戏）----
OUT = '/home/nick/workspace/h3m-i18n/repair-queue-20261210/repaired/Gantasillusion-en.h3m'
# ---- 已崩溃的旧产物（用于如实比对是否逐字节相同）----
CRASHED = '/home/nick/workspace/h3m-i18n/repair-queue-20261210/crashed-originals/Gantasillusion.h3m.crashed-c43015cb'
CRASHED_MD5 = 'c43015cb0301adf2634248a31a061bdd'


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def log(msg):
    print('[%s] %s' % (time.strftime('%H:%M:%S'), msg), flush=True)


def main():
    R = {}
    R['h3mtxt_path'] = H3MTXT
    R['h3mtxt_md5'] = md5(H3MTXT)
    R['h3mtxt_md5_ok'] = R['h3mtxt_md5'] == EXPECTED_H3MTXT_MD5
    R['src_path'] = SRC
    R['src_md5'] = md5(SRC)
    R['src_md5_ok'] = R['src_md5'] == SRC_MD5
    R['out_path'] = OUT
    R['crashed_md5'] = CRASHED_MD5

    if not R['h3mtxt_md5_ok'] or not R['src_md5_ok']:
        R['verdict'] = 'NOT_DONE identity check failed'
        print(json.dumps(R, ensure_ascii=False, indent=2))
        return 2

    # 1) 源图 -> JSON
    doc, rc, err = P.doc_of(SRC)
    R['extract_rc'] = rc
    if doc is None:
        R['verdict'] = 'NOT_DONE extract failed rc=%s %s' % (rc, err)
        print(json.dumps(R, ensure_ascii=False, indent=2))
        return 3
    R['doc_bytes'] = len(doc)
    R['doc_crc32'] = __import__('zlib').crc32(doc) & 0xffffffff

    # 2) 解析所有字符串，找目标（物理判据：body 含 >=0x80 字节）
    root = P.parse_doc(doc)
    strings = P.collect(root)
    targets = []
    for path, field, s, e, body in strings:
        if any(b >= 0x80 for b in body):
            targets.append((s, e, body, field))
    R['n_strings'] = len(strings)
    R['n_targets'] = len(targets)
    R['zh_before'] = CAT.count_zh(doc)[0]
    src_texts = [P.json_unescape(b) for _s, _e, b, _f in targets]
    R['target_sample'] = [t[:60] for t in src_texts[:6]]

    # 3) 翻译：缓存优先；缺失才调 DeepSeek（环境变量 key/base/model）
    tr = P.Translator(key=os.environ.get('DEEPSEEK_API_KEY') or None)
    base = os.environ.get('DEEPSEEK_BASE_URL', '')
    if base:
        if base.rstrip('/').endswith('/v1'):
            P.API_URL = base.rstrip('/') + '/chat/completions'
        else:
            P.API_URL = base.rstrip('/') + '/v1/chat/completions'
    P.MODEL = os.environ.get('DEEPSEEK_MODEL', P.MODEL)
    R['cache_entries_before'] = len(tr.cache)
    cache_hits = sum(1 for t in set(src_texts) if t in tr.cache)
    missing = [t for t in dict.fromkeys(src_texts) if t not in tr.cache]
    R['unique_targets'] = len(set(src_texts))
    R['cache_hits'] = cache_hits
    R['cache_misses'] = len(missing)
    if missing:
        log('%d target(s) missing from cache, calling DeepSeek' % len(missing))
        _trans, n_new = tr.translate(src_texts, log)
        R['api_new'] = n_new
    else:
        R['api_new'] = 0
    trans = {t: tr.cache.get(t, P.Translator.sanitize(t)) for t in set(src_texts)}
    R['n_missing_after'] = sum(1 for t in src_texts if t not in tr.cache)

    # 4) splice：左到右装配，不手算任何长度/偏移
    pieces, cur = [], 0
    for (s, e, body, field), text in zip(targets, src_texts):
        pieces.append(doc[cur:s])
        pieces.append(b'"' + P.json_escape(trans[text]) + b'"')
        cur = e
    pieces.append(doc[cur:])
    patched = b''.join(pieces)
    R['patched_bytes'] = len(patched)
    jp = os.path.join(SCRATCH, 'gant.patched.json')
    open(jp, 'wb').write(patched)

    # 5) h3mtxt 写回 epic 落点
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    enc_rc, enc_err = P.encode_doc(patched, OUT, tag='gant')
    R['encode_rc'] = enc_rc
    R['encode_err'] = enc_err
    if enc_rc != 0 or not os.path.exists(OUT):
        R['verdict'] = 'NOT_DONE encode failed rc=%s %s' % (enc_rc, enc_err)
        print(json.dumps(R, ensure_ascii=False, indent=2))
        return 4
    R['product_md5'] = md5(OUT)
    R['product_bytes'] = os.path.getsize(OUT)
    R['same_as_crashed'] = R['product_md5'] == CRASHED_MD5

    gates = {}

    # G1: 读译件 rc=0；再写回 -> 再读 rc=0 且文档稳定
    pdoc, prc, perr = P.doc_of(OUT)
    gates['G1_readback_rc'] = prc
    if pdoc is not None:
        gates['G1_inner_bytes'] = len(P.payload(open(OUT, 'rb').read()))
        ctl = os.path.join(SCRATCH, 'gant.ctl.h3m')
        crc, cerr = P.encode_doc(pdoc, ctl, tag='gant.ctl')
        gates['G1_reencode_rc'] = crc
        if crc == 0:
            pdoc2 = P.doc_of(ctl)[0]
            gates['G1_second_readback_rc'] = 0 if pdoc2 is not None else -1
            gates['G1_doc_stable'] = (pdoc == pdoc2)
    else:
        gates['G1_readback_err'] = perr

    # G1b: 保真度——把原始 JSON 原样经 h3mtxt 写回，解压 payload 与源图逐字节一致
    basep = os.path.join(SCRATCH, 'gant.base.h3m')
    brc, berr = P.encode_doc(doc, basep, tag='gant.base')
    gates['G1b_base_encode_rc'] = brc
    if brc == 0:
        src_payload = P.payload(open(SRC, 'rb').read())
        base_payload = P.payload(open(basep, 'rb').read())
        gates['G1b_payload_src_md5'] = hashlib.md5(src_payload).hexdigest()
        gates['G1b_payload_base_md5'] = hashlib.md5(base_payload).hexdigest()
        gates['G1b_payload_identical'] = (src_payload == base_payload)
        gates['G1b_payload_bytes'] = len(src_payload)
    else:
        gates['G1b_base_encode_err'] = berr

    # G2: 结构骨架相同 + 未翻译串逐字节一致
    if pdoc is not None:
        proot = P.parse_doc(pdoc)
        pstrings = P.collect(proot)
        gates['G2_skeleton_equal'] = (
            P.normalize_tree(root, doc) == P.normalize_tree(proot, pdoc))
        gates['G2_string_count'] = [len(strings), len(pstrings)]
        target_starts = {s for s, _e, _b, _f in targets}
        bad = []
        if len(strings) == len(pstrings):
            for (op, of, os_, oe, ob), (pp, pf, ps, pe, pb) in zip(strings, pstrings):
                if os_ in target_starts:
                    continue
                if ob != pb:
                    bad.append((of, ob[:40], pb[:40]))
        gates['G2_untranslated_identical'] = (not bad) and gates['G2_string_count'][0] == gates['G2_string_count'][1]
        gates['G2_untranslated_checked'] = len(strings) - len(targets)
        gates['G2_untranslated_diffs'] = bad[:5]

        # G3: 纯 ASCII + census_v9 口径残留汉字 = 0
        non_ascii = [(f, s, b[:40]) for _p, f, s, e, b in pstrings
                     if any(x >= 0x80 for x in b)]
        gates['G3_nonascii_strings'] = len(non_ascii)
        gates['G3_nonascii_sample'] = [(f, b) for f, s, b in non_ascii[:8]]
        gates['G3_ascii_ok'] = not non_ascii
        gates['G3_zh_after'] = CAT.count_zh(pdoc)[0]
        gates['G3_zh_zero'] = gates['G3_zh_after'] == 0
    R['gates'] = gates

    ok = all([
        gates.get('G1_readback_rc') == 0,
        gates.get('G1_reencode_rc') == 0,
        gates.get('G1_second_readback_rc') == 0,
        gates.get('G1_doc_stable') is True,
        gates.get('G1b_base_encode_rc') == 0,
        gates.get('G1b_payload_identical') is True,
        gates.get('G2_skeleton_equal') is True,
        gates.get('G2_untranslated_identical') is True,
        gates.get('G3_ascii_ok') is True,
        gates.get('G3_zh_zero') is True,
    ])
    R['structural_gates_pass'] = ok
    R['verdict'] = 'STRUCTURAL_PASS' if ok else 'STRUCTURAL_FAIL'
    R['capability_boundary'] = (
        '自检只证明文件结构合法，不证明引擎建列表不崩，'
        '引擎验证由操作员真人装回后做')

    result_path = os.path.join(EV, 'gant-repair-result.json')
    json.dump(R, open(result_path, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print(json.dumps(R, ensure_ascii=False, indent=2))
    print('\n[result json] %s' % result_path, flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
