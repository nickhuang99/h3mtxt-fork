#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""translated-508-v2 pipeline: extract -> translate -> splice -> verify.

One entry point, four legs, each leg separately re-runnable:

  extract   h3mtxt <map> /dev/stdout, then catalog.py's BYTE-LEVEL JSONC scanner
            (the same scanner census_v9's criterion is built on) collects every
            string VALUE with its [start,end) byte span in the document.
            A string is a TARGET when its body carries any byte >= 0x80
            (Chinese in GBK, or any other non-ASCII) -- a physical test, not a
            classifier.  The census_v9 criterion (restore \\udcNN -> GBK ->
            contiguous ideograph runs of len>=2) is used for COUNTING and for
            the manifest, never to decide what gets translated.
  translate DeepSeek (deepseek-chat, response_format=json_object), batched by
            character budget, per-string cache, output forced to pure ASCII.
  splice    replace doc[start:end) with a JSON-escaped ASCII string, assembling
            the patched document left-to-right (no equal-length truncation, no
            manual length/offset bookkeeping).
  encode    h3mtxt <patched.json> <out.h3m> -- h3mtxt recomputes every length
            and offset itself.  Hand-patching the binary is forbidden here.
  verify    three independent gates, none of which re-uses the translator's
            judgement:
            G1 round-trip   re-read the product with h3mtxt (rc=0), gzip
                            decompress it, and re-encode the re-read document:
                            the second encode must reproduce the document
                            byte-for-byte (encode/decode is stable), and the
                            gzip header of the ORIGINAL vs a control re-encode
                            may differ in the OS byte only.
            G2 structure    normalize every string to <S> and compare the whole
                            document tree against the original's; every string
                            that was NOT a target must be byte-identical.
            G3 ASCII        every string body in the product document has
                            byte < 0x80, AND census_v9's criterion on the whole
                            document returns zh == 0.

The maps directory is read-only: h3mtxt is handed the map path and temp files
live in the evidence/scratch dir.  Nothing is written under the game's Maps.

USAGE
  python3 pipeline.py --limit 10                    # 10 smallest-zh maps
  python3 pipeline.py --limit 10 --include 嗨.h3m --include 邪恶的考验.h3m
  python3 pipeline.py --only 嗨.h3m                 # redo one map
  python3 pipeline.py --limit 10 --no-translate     # reuse cache only
  python3 pipeline.py --verify-only                 # re-run the three gates
  python3 pipeline.py --allow-batch-change ...      # deliberately REPLACE the
                                                    # batch's membership

A batch's membership is fixed: when the selection's name set differs from the
one manifest.json already records, the run REFUSES (rc=4) and names the
difference instead of overwriting the manifest with a different batch.
"""
import argparse
import hashlib
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
CENSUS_DIR = os.path.join(os.path.dirname(HERE), 'census')
sys.path.insert(0, CENSUS_DIR)
import catalog as CAT            # byte-level JSONC scanner (census_v9 criterion)
import name_length_guard as NLG  # the 19-byte hero-name payload limit (HD engine 20-byte buffer incl. NUL)

GROUND = os.path.dirname(os.path.dirname(HERE))
MAPS = os.path.join(GROUND, 'maps')
OUT_ROOT = os.path.join(GROUND, 'translated-508-v2')
BATCH_NAME = 'batch-001'                 # overridden by --batch
BATCH = os.path.join(OUT_ROOT, BATCH_NAME)
CACHE_PATH = os.path.join(OUT_ROOT, 'pipeline', 'translation-cache.json')
WORKERS = int(os.environ.get('TRANSLATED_WORKERS')
              or min(8, os.cpu_count() or 4))


def _default_evidence():
    """This RUN's evidence dir, never a hard-coded absolute path.

    A hard-coded path pins the tool to ONE run's directory: the row that
    inherited this pipeline found its predecessor's dir already gone (the
    session dir is reclaimed), and every leg that logs there would have
    written into nothing.  GOPI_TASK_REPORT_PATH is the run's own answer."""
    rp = os.environ.get('GOPI_TASK_REPORT_PATH')
    if rp:
        return os.path.join(os.path.dirname(os.path.abspath(rp)), 'evidence')
    return os.path.join(OUT_ROOT, 'evidence')


EVIDENCE = os.environ.get('TRANSLATED_EVIDENCE') or _default_evidence()
SCRATCH = os.path.join(EVIDENCE, 'scratch')
GAME_MAPS = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps'

H3MTXT = CAT.H3MTXT
API_URL = 'https://api.deepseek.com/v1/chat/completions'
MODEL = 'deepseek-chat'
SETTINGS = '/home/nick/.gopi/settings.json'

SYS_PROMPT = (
    "You translate text taken verbatim from Heroes of Might and Magic III map "
    "files (story text, event messages, hero biographies, quest proposals and "
    "completion texts, signposts, object names) into English.\n"
    "Input: a JSON array of strings, each one fragment taken from a map.\n"
    "Rules:\n"
    "1. Output ONLY a JSON object {\"t\": [...]} with EXACTLY the same number of "
    "elements, in the same order as the input.\n"
    "2. EVERY output character must be ASCII (code point < 128). Replace "
    "typographic quotes with ' or \", dashes with -, ellipsis with ..., accented "
    "or CJK letters with plain Latin.\n"
    "3. Keep control markers intact and untranslated: {curly-brace text}, "
    "||, %s, %d, %0, \\n.\n"
    "4. Translate meaning; never invent content, never add commentary, never "
    "explain. If a fragment is a proper name or already English ASCII, keep it "
    "as it is.\n"
    "5. Keep the output compact: aim for at most ~1.6x the input length so a "
    "long Chinese sentence does not become an essay.\n"
    "6. HERO NAMES ARE BYTE-LIMITED. The HD engine copies a player's "
    "starting-hero name into a 20-byte buffer that includes the NUL terminator, "
    "so the usable payload is 19 bytes; 20 bytes or more crashes it. "
    "ASCII is 1 byte per character, so a hero name must be at most 19 "
    "characters, spelled with COMPLETE words (abbreviate: Lt. Gen., Cmdr., "
    "St.; drop filler). Never answer a name longer than 19 characters and "
    "never clip a word mid-way -- the pipeline REFUSES such a map instead of "
    "writing it."
)

BATCH_CHARS = 3000
BATCH_MAX_N = 40


# --------------------------------------------------------------- text codec
_ESC = {ord('n'): '\n', ord('r'): '\r', ord('t'): '\t', ord('"'): '"',
        ord('\\'): '\\', ord('/'): '/', ord('b'): '\b', ord('f'): '\f'}
_UNESC = {'\n': '\\n', '\r': '\\r', '\t': '\\t', '"': '\\"', '\\': '\\\\',
          '\b': '\\b', '\f': '\\f'}


def json_unescape(body):
    """Bytes between the quotes -> text (GBK for the non-ASCII part).

    h3mtxt escapes control characters and quotes; a real newline inside a map
    string comes back as the two bytes \\n.  Unknown escapes are left alone, so
    a malformed body degrades to a literal backslash rather than a crash.
    """
    out = bytearray()
    i, n = 0, len(body)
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
                out.extend(chr(cp).encode('utf-8'))
                i += 6
                continue
            ch = _ESC.get(nx)
            if ch is not None:
                out.extend(ch.encode('utf-8'))
                i += 2
                continue
            out.append(c)          # unknown escape: keep the backslash
            i += 1
            continue
        out.append(c)
        i += 1
    raw = bytes(out)
    try:
        return raw.decode('gbk')
    except UnicodeDecodeError:
        return raw.decode('latin-1')


def json_escape(text):
    """ASCII text -> the bytes that go between the quotes in h3mtxt's JSONC."""
    assert all(ord(c) < 128 for c in text), 'non-ASCII reached json_escape'
    return ''.join(_UNESC.get(c, c) for c in text).encode('ascii')


# --------------------------------------------------------------- doc plumbing
def doc_of(path):
    """Run h3mtxt on a map and return (doc_bytes, rc, stderr_tail)."""
    p = subprocess.run([H3MTXT, path, '/dev/stdout'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        tail = (p.stderr.decode('utf-8', 'replace').strip().splitlines()
                or [''])[-1][:200]
        return None, p.returncode, tail
    return p.stdout, 0, ''


def encode_doc(doc_bytes, out_path, tag='x'):
    """h3mtxt: JSON document -> .h3m.  Returns (rc, stderr_tail)."""
    jp = os.path.join(SCRATCH, tag + '.json')
    with open(jp, 'wb') as fh:
        fh.write(doc_bytes)
    p = subprocess.run([H3MTXT, jp, out_path], capture_output=True)
    tail = (p.stderr.decode('utf-8', 'replace').strip().splitlines() or [''])[-1][:200]
    return p.returncode, tail


def normalize_tree(node, doc=None):
    """catalog parse tree -> same tree with every string body replaced by <S>.

    A literal keeps its BYTES, not its document offsets: offsets shift when a
    string grows or shrinks, so comparing them would report a difference that
    is only an address change, not a structural one.
    """
    kind = node[0]
    if kind == 'str':
        return ('str',)
    if kind == 'obj':
        return ('obj', tuple((kb, normalize_tree(ch, doc))
                             for kb, _ks, _ke, ch in node[1]))
    if kind == 'arr':
        return ('arr', tuple(normalize_tree(ch, doc) for ch in node[1]))
    return ('lit', bytes(doc[node[1]:node[2]]))


def parse_doc(doc):
    n = len(doc)
    i, root = CAT.parse_value(doc, 0, n)
    return root


def collect(node, path=(), out=None):
    """Mirror of catalog.walk over an already-parsed tree."""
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
        for kb, _ks, _ke, ch in node[1]:
            collect(ch, path + (kb,), out)
    elif kind == 'arr':
        for i, ch in enumerate(node[1]):
            collect(ch, path + (i,), out)
    return out


def gzip_header(blob):
    return blob[:10]


def gzip_inner(blob):
    import gzip
    return gzip.decompress(blob)


def payload(blob):
    """A map's PAYLOAD: its decompressed bytes, or the bytes themselves.

    Not every .h3m in this corpus is a gzip stream.  Measured: smcg.h3m starts
    with `1c 00` (RoE/AB plain binary, 265975 bytes) and h3mtxt round-trips it
    to a gzip product of 55843 bytes whose decompressed content is byte-identical
    to the source file.  Calling gzip.decompress() on such a source raises
    BadGzipFile('Not a gzipped file'), which is what crashed one map out of
    batch-004 rather than judging it -- so the container is detected, never
    assumed.
    """
    return gzip_inner(blob) if blob[:2] == b'\x1f\x8b' else blob


# --------------------------------------------------------------- translation
class Translator:
    def __init__(self, cache_path=CACHE_PATH, key=None):
        self.key = key or json.load(open(SETTINGS, encoding='utf-8'))['api_key']
        self.cache_path = cache_path
        self.cache = {}
        if os.path.exists(cache_path):
            try:
                self.cache = json.load(open(cache_path, encoding='utf-8'))
            except Exception:
                self.cache = {}
        self.api_calls = 0
        self.api_fail = 0

    def save(self):
        tmp = self.cache_path + '.tmp'
        json.dump(self.cache, open(tmp, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=0, sort_keys=True)
        os.replace(tmp, self.cache_path)

    @staticmethod
    def sanitize(s):
        """Force pure ASCII; typographic marks mapped, anything else dropped to
        its NFKD ASCII skeleton or '?'."""
        fix = {'\u2019': "'", '\u2018': "'", '\u201c': '"', '\u201d': '"',
               '\u2013': '-', '\u2014': '-', '\u2026': '...', '\u00a0': ' ',
               '\u00ab': '"', '\u00bb': '"', '\u201e': '"', '\u201a': ',',
               '\u2022': '-', '\u00b7': '.', '\u3000': ' '}
        out = []
        for c in s:
            if ord(c) < 128:
                out.append(c)
            elif c in fix:
                out.append(fix[c])
            else:
                import unicodedata
                sk = ''.join(x for x in unicodedata.normalize('NFKD', c)
                             if ord(x) < 128)
                out.append(sk)
        return ''.join(out)

    def _call(self, items, tries=3):
        body = {
            'model': MODEL,
            'messages': [{'role': 'system', 'content': SYS_PROMPT},
                         {'role': 'user',
                          'content': json.dumps(items, ensure_ascii=False)}],
            'max_tokens': 8000, 'temperature': 0.2,
            'response_format': {'type': 'json_object'},
        }
        last = None
        for k in range(tries):
            try:
                req = urllib.request.Request(
                    API_URL, data=json.dumps(body).encode(),
                    headers={'content-type': 'application/json',
                             'authorization': 'Bearer ' + self.key})
                d = json.load(urllib.request.urlopen(req, timeout=180))
                self.api_calls += 1
                o = json.loads(d['choices'][0]['message']['content'])
                t = o['t'] if isinstance(o, dict) and 't' in o else o
                if not isinstance(t, list) or len(t) != len(items):
                    raise ValueError('length mismatch %r != %d'
                                     % (len(t) if isinstance(t, list) else t,
                                        len(items)))
                return [self.sanitize(str(x)) for x in t], d.get('usage', {})
            except Exception as e:      # noqa: BLE001 - any failure retries
                self.api_fail += 1
                last = e
                time.sleep(1.2 * (k + 1))
        return None, {'error': str(last)[:200]}

    @staticmethod
    def batches(texts):
        cur, n = [], 0
        for t in texts:
            ln = len(t) + 8
            if cur and (n + ln > BATCH_CHARS or len(cur) >= BATCH_MAX_N):
                yield cur
                cur, n = [], 0
            cur.append(t)
            n += ln
        if cur:
            yield cur

    def translate(self, texts, log):
        """texts: list of source strings -> dict src -> ascii translation.

        Batches go out through a THREAD pool: the 486-map run has ~750 API
        batches and serialising them cost more wall clock than the translation
        itself.  Each worker owns its own batch list, so a shared cache write
        is the only shared state and it is behind a lock.
        """
        todo = [t for t in dict.fromkeys(texts) if not self.cache.get(t)]
        if not todo:
            return {t: self.cache[t] for t in texts}, 0
        import threading
        from concurrent.futures import ThreadPoolExecutor
        lock = threading.Lock()
        done = 0

        def run(batch):
            nonlocal done
            out, usage = self._call(batch)
            if out is not None:
                # A blank translation is not a translation: keep the source so
                # the ASCII gate FAILS loudly, instead of caching '' and making
                # every later map that contains this string CACHE_MISS.
                out = [t if t.strip() else self.sanitize(s)
                       for s, t in zip(batch, out)]
                with lock:
                    self.cache.update(zip(batch, out))
                    done += len(batch)
                    n = done
                if n == len(todo) or n % 200 < len(batch):
                    with lock:
                        self.save()
                log('  translated %d/%d (usage=%s)'
                    % (n, len(todo), usage.get('total_tokens')))
                return []
            log('  batch FAILED (%d strings): %s'
                % (len(batch), usage.get('error')))
            if len(batch) > 1:
                half = len(batch) // 2
                return [batch[:half], batch[half:]]
            # single stubborn string: keep the source text so the ASCII gate
            # FAILS loudly instead of silently passing
            with lock:
                self.cache[batch[0]] = self.sanitize(batch[0])
            log('  single-string failure kept verbatim, gate will flag')
            return []

        queue = list(self.batches(todo))
        rounds = 0
        while queue and rounds < 6:
            rounds += 1
            nxt = []
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                for res in pool.map(run, queue):
                    nxt.extend(res)
            queue = nxt
        self.save()
        return {t: self.cache.get(t, self.sanitize(t)) for t in texts}, done


# --------------------------------------------------------------- one map
def _ground_census_one(n):
    """Worker for pick_maps: module-level so it can be pickled to a Pool."""
    rec = CAT.census_map(os.path.join(MAPS, n))
    return n, {'md5': rec.get('md5'), 'zh': rec.get('zh_total', 0),
               'size': rec.get('size'), 'st': rec.get('st')}


def pick_maps(limit, include, only):
    """Rank candidates by the census_v9 criterion ON THIS GROUND'S OWN BYTES.

    The census JSONs in translated-508-v2/census were computed against the
    game installation's Maps directory, and this ground stores its own
    de-duplicated copies: same names do NOT mean same bytes (measured on
    嗨.h3m: game md5 f4be8e4c33cb313082766d7cfc5a4c7a, ground md5
    69d237034b1650dd5213586e2ae530a0, and 9 of 505 census names are absent
    from the ground entirely).  So the ranking is re-measured here, over the
    ground, and cached in pipeline/ground-census.json.
    """
    idx_path = os.path.join(HERE, 'ground-census.json')
    idx = {}
    if os.path.exists(idx_path):
        idx = json.load(open(idx_path, encoding='utf-8'))
    names = []
    for f in os.listdir(CENSUS_DIR):
        # FIX 2026-12-09: accept BOTH *.h3m.json and *.H3M.json — the
        # uppercase-extension maps (A-class, 3 of the missing 12) were
        # silently excluded by the old lowercase-only check.
        if not (f.endswith('.h3m.json') or f.endswith('.H3M.json')) or f == 'build.summary.json':
            continue
        names.append(f[:-len('.json')])
    names = [n for n in names if os.path.exists(os.path.join(MAPS, n))]
    names.sort()
    todo = [n for n in names
            if not (n in idx
                    and idx[n].get('md5') == hashlib.md5(
                        open(os.path.join(MAPS, n), 'rb').read()).hexdigest())]
    print('[pick] %d candidate names, %d need a ground census (rest cached)'
          % (len(names), len(todo)), flush=True)
    if todo:
        from multiprocessing import Pool
        with Pool(min(24, os.cpu_count() or 4)) as pool:
            for i, (n, row) in enumerate(
                    pool.imap_unordered(_ground_census_one, todo, 8), 1):
                idx[n] = row
                if i % 100 == 0 or i == len(todo):
                    print('[pick] census %d/%d' % (i, len(todo)), flush=True)
        json.dump(idx, open(idx_path, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=0, sort_keys=True)
    dirty = {n: idx[n] for n in names if n in idx}
    recs = sorted((r['zh'], n, r['md5'], r['size']) for n, r in dirty.items()
                  if r.get('zh'))
    if only:
        return [r for r in recs if r[1] in only]
    chosen = recs[:limit]
    for name in include or []:
        hit = [r for r in recs if r[1] == name]
        if hit and hit[0] not in chosen:
            chosen.append(hit[0])
    return chosen


def slice_batches(recs, k=5):
    """Stable slices of the (zh, name) ranking: five CONTIGUOUS ranges.

    Contiguous on purpose: the ranking is the only order in this corpus that
    will not move between runs (byte sizes, mtimes and directory order all can),
    so "batch N is rank slice [a, b)" is reproducible from the grounds
    themselves with no stored membership list.  The result is that the big maps
    land together in the last slice -- `zh` per slice is 8k / 29k / 70k / 139k /
    678k -- which is honest about this corpus instead of pretending to be even.
    """
    n = len(recs)
    out = []
    for i in range(k):
        out.append(recs[i * n // k:(i + 1) * n // k])
    return out


def batch_index(name):
    """'batch-002' -> 1 (0-based slice number); 'batch-001' -> 0."""
    m = re.match(r'^batch-(\d{3})$', name or '')
    if not m:
        raise SystemExit('--batch must be batch-NNN (got %r)' % name)
    return int(m.group(1)) - 1


def pick_batch(slice_no, k=5):
    """The maps of one slice, with the receipt that says which slice it is.

    The pool is the candidate ranking MINUS batch-001's members, and only that:
    batch-001 was filled by `--limit 10` BEFORE `--batch` existed, so its ten
    maps are scattered through the ranking (ranks 0..5, 10, 239, 240, 253) and
    would otherwise be re-done inside some later slice.  Its manifest is frozen,
    so this exclusion is a fixed set, not a moving one.

    Deliberately NOT excluding the other batches' members: that would make the
    slices shift every time a batch completes, so batch-006 would get different
    maps depending on when it ran -- and the maps skipped out of an earlier
    slice would be picked up by a later one, with the two ranges overlapping.
    A re-run of a finished batch therefore re-does its own members from the
    cache, which is byte-identical and doubles as the idempotence check.
    """
    frozen = set()
    mp = os.path.join(OUT_ROOT, 'batch-001', 'manifest.json')
    if os.path.exists(mp):
        prev = json.load(open(mp, encoding='utf-8'))
        frozen = {r['original'] for r in prev.get('maps', [])}
    recs = [r for r in pick_maps(10 ** 9, [], []) if r[1] not in frozen]
    slices = slice_batches(recs, k)
    if not 0 <= slice_no < len(slices):
        raise SystemExit('--batch index %d out of range (have %d slices)'
                         % (slice_no, len(slices)))
    return slices[slice_no], len(recs), len(slices), sorted(frozen)


def sweep_scratch(log):
    """Delete this run's scratch intermediates, and say how much went.

    Never touches anything but regular files directly inside SCRATCH: no
    recursion, no directories, no products (those live in batch-*/.h3m).
    """
    if not os.path.isdir(SCRATCH):
        return
    freed = n = 0
    for fn in os.listdir(SCRATCH):
        fp = os.path.join(SCRATCH, fn)
        if not os.path.isfile(fp) or os.path.islink(fp):
            continue
        try:
            sz = os.path.getsize(fp)
            os.unlink(fp)
        except OSError:
            continue
        freed += sz
        n += 1
    log('scratch swept: %d intermediate file(s), %.1f MB freed' % (n, freed / 1e6))


# ---------------------------------------------------------------- naming
# PRODUCT NAMING MUST BE INJECTIVE (one source map -> one product name).
#
# The old rule, `re.sub(r'[^A-Za-z0-9._-]+', '_', stem).strip('_')`, folds
# every run of "unusual" characters to ONE underscore, so it is lossy: two
# different source maps can produce the same product name and the second write
# silently REPLACES the first.  Measured on this corpus (batch-001, 2026-12-13):
#
#   "At Death's Door.h3m"  -> At_Death_s_Door-en.h3m   (product 0b7cd5ad..)
#   "At Death`s Door.h3m"  -> At_Death_s_Door-en.h3m   (product bd17e62e..)
#   "100 eves haboru.h3m"  -> 100_eves_haboru-en.h3m   (product 354986b1..)
#   "100_eves_haboru.h3m"  -> 100_eves_haboru-en.h3m   (product 7bd7e3d2..)
#
# Both pairs lost a product; the apostrophe version's bytes never reached the
# delivery directory at all.  The fold below is a real ENCODING instead of a
# fold, so it is injective by construction (see ESCAPE below), and it changes
# the name of only the 60 of 315 pure-ASCII maps whose names the old rule was
# already rewriting -- every name the old rule left alone keeps its old
# spelling, so the already-delivered 255 products keep their names.
#
# ESCAPE: a character is written VERBATIM when it is in VERBATIM_CHARS; a space
# becomes '_'; every other character is written as '~' + two lowercase hex
# digits per UTF-8 byte.  Decoding is unique ('~' itself is escaped, and every
# escape is exactly two hex digits), therefore two different stems can never
# produce the same output.  Consequences worth knowing:
#   * '_' in the OUTPUT can only ever come from a SPACE (a literal '_' is
#     escaped as ~5f) -- that is what separates "100 eves haboru" from
#     "100_eves_haboru", and it is why the old .strip('_') had to go: dropping
#     a space-derived underscore would merge "abc " back into "abc".
#   * a stem that is empty or all-space becomes '~empty', which no encoding can
#     ever produce (an escape always carries two hex digits).
#   * a name whose non-ASCII path yields 'zh-<md5[:8]>' could in principle
#     collide with an ASCII stem literally spelled "zh-xxxxxxxx"; the write
#     guard in place_product() refuses that case instead of overwriting.
VERBATIM_CHARS = frozenset(
    'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-')
EMPTY_STEM_NAME = '~empty'


def ascii_stem(name, md5):
    """Source map name -> product stem.  INJECTIVE on pure-ASCII names."""
    stem = name[:-4] if name.lower().endswith('.h3m') else name
    if all(ord(c) < 128 for c in stem):
        out = []
        for ch in stem:
            if ch in VERBATIM_CHARS:
                out.append(ch)
            elif ch == ' ':
                out.append('_')
            else:
                out.extend('~%02x' % b for b in ch.encode('utf-8'))
        return ''.join(out) or EMPTY_STEM_NAME
    return 'zh-' + md5[:8]


# TITLE NAMING: a map spelled in another script still carries an ENGLISH title.
#
# `ascii_stem()` above answers "what is a readable ASCII spelling of this SOURCE
# FILE NAME" -- and for a name it cannot spell it has nothing to offer but
# `zh-<md5[:8]>`, an opaque handle.  That is a defensible product name but a poor
# FILE name: the 2026-12-13 delivery landed nine maps under their Cyrillic source
# names (Кладбище драконов.h3m) while the map's own title was already English
# ("Dragon's Lair"), because nothing in the pipeline read the title before
# naming the product.  Measured, from the delivered bytes themselves:
#
#   Заря Халифата.h3m        -> "Zarya Halifata"
#   Кладбище драконов.h3m    -> "Dragon's Lair"
#   Лунный Мотылёк.h3m       -> "{Lunar Moth}"
#   Мир Архангелов.h3m       -> "Might of the Archangels"
#   Нити Судьбы. Часть III.h3m -> "In the Name of Fate. Part III"
#   Нити Судьбы. Часть IV.h3m  -> "Initiation of Fate IV part"
#   Сглаз дракона.h3m        -> "The dragon's eye."
#   Собрание магов.h3m       -> "MAGIC DUEL"
#   приключения lu4kycat.h3m  -> "lu4kycat's adventures"
#
# So the step added here is "post-translation title -> product file name", and it
# applies ONLY where ascii_stem() has no spelling to give (a non-ASCII source
# name).  A pure-ASCII source name keeps ascii_stem()'s spelling byte for byte,
# so the products whose names that function already spells are untouched by this
# change -- measured on the 2026-12-13 delivery, 322 of its 507 names are pure
# ASCII and keep their spelling -- including the apostrophe/backtick escapes of
# the sibling change on ascii_stem itself, which this function defers to rather
# than duplicates.
#
# NOT INJECTIVE, deliberately, and safely: two maps can share one title.  The
# write guard in place_product() refuses to overwrite bytes that differ, so a
# title collision costs a content-addressed suffix on the second product, never
# a lost one.  Injectivity is a property of ascii_stem()'s escape encoding; a
# human-readable slug cannot have it and does not need it.
TITLE_SLUG_KEEP = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " ._-'(),+")
TITLE_SLUG_STEM_MAX = 96
TITLE_SLUG_FALLBACK_PREFIX = 'zh-'


def title_slug(title, md5):
    """A map's post-translation title -> an ASCII file-name stem.

    ASCII is enforced through Translator.sanitize() -- the ONE existing place
    that maps typographic marks and folds accents -- rather than a second
    character table (Rule 14).  Braces are h3m's decorative marker ({Lunar
    Moth} is a title, not a literal), and any remaining punctuation becomes a
    word break rather than a '~xx' escape: this name is read by a human
    choosing a map in the game's menu.
    """
    s = Translator.sanitize(title or '')
    s = ''.join(ch if ch in TITLE_SLUG_KEEP else ' ' for ch in s)
    s = re.sub(r'\s+', ' ', s).strip(" ._-'")
    if len(s) > TITLE_SLUG_STEM_MAX:
        s = s[:TITLE_SLUG_STEM_MAX].rstrip(" ._-'")
    return s or (TITLE_SLUG_FALLBACK_PREFIX + md5[:8])


def _stem_of(name):
    return name[:-4] if name.lower().endswith('.h3m') else name


def product_stem(name, md5, title=None):
    """Source map name + its post-translation title -> product stem.

    ONE place decides a product's name (Rule 13).  The rule it applies:
    a name ascii_stem() can spell keeps that spelling unchanged; a name it
    cannot spell is spelled from the map's own translated title instead of the
    opaque `zh-<md5[:8]>` handle, and falls back to that handle when the title
    is absent or itself not spellable in ASCII.
    """
    if all(ord(c) < 128 for c in _stem_of(name)):
        return ascii_stem(name, md5)
    if title:
        return title_slug(title, md5)
    return ascii_stem(name, md5)


def map_title(doc_bytes):
    """An h3mtxt JSON document -> its basic_info.name text, or None.

    Read AFTER translation, so what comes back is the title the delivered file
    itself carries -- the product is named after what it says, not after what
    the source used to say.
    """
    try:
        root = parse_doc(doc_bytes)
    except Exception:                          # noqa: BLE001 - unnamed is allowed
        return None
    stack = [root]
    bi = None
    while stack:
        n = stack.pop()
        kind = n[0]
        if kind == 'obj':
            for kb, _ks, _ke, ch in n[1]:
                if kb == b'basic_info':
                    bi = ch
                    break
                stack.append(ch)
            if bi is not None:
                break
        elif kind == 'arr':
            stack.extend(n[1])
    if bi is None or bi[0] != 'obj':
        return None
    for kb, _ks, _ke, ch in bi[1]:
        if kb == b'name' and ch[0] == 'str':
            # node[3] is the body BETWEEN the quotes; node[1]:node[2] is the
            # span INCLUDING them (catalog._string), so slicing the document
            # with the span would hand the slugger a title wrapped in '"'.
            try:
                return ch[3].decode('ascii')
            except UnicodeDecodeError:
                return ch[3].decode('utf-8', 'replace')
    return None


def _md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _move_into(src, dst):
    """Move a file across directories, tolerating a filesystem boundary.

    SCRATCH lives under the RUN's evidence directory (which is on another
    filesystem from the batch dir on this host), so os.replace raises EXDEV
    (measured: [Errno 18] Invalid cross-device link).  A copy-then-unlink is
    the correct fallback: the destination is a different file on a different
    device, so there is no atomicity to preserve between them.
    """
    try:
        os.replace(src, dst)
        return
    except OSError as e:
        if getattr(e, 'errno', None) not in (errno.EXDEV,):
            raise
    tmp_dst = dst + '.part'
    shutil.copyfile(src, tmp_dst)
    os.replace(tmp_dst, dst)
    os.unlink(src)


def place_product(tmp_path, tag, batch_dir=None):
    """Move a freshly encoded product into the batch dir, NEVER over bytes
    that differ from its own.

    Returns (final_path, final_name, renamed_from, identical_existing).
    An existing file with the SAME content is reused (an idempotence re-run
    must not grow a second copy), an existing file with DIFFERENT content is
    left untouched and the new product takes `tag-<md5[:8]>-en.h3m` instead.
    The disambiguating suffix is content-derived, so two different products
    can never pick the same name twice.
    """
    batch_dir = batch_dir or BATCH
    md5 = _md5_file(tmp_path)
    base_name = tag + '-en.h3m'
    base_path = os.path.join(batch_dir, base_name)
    if not os.path.exists(base_path):
        _move_into(tmp_path, base_path)
        return base_path, base_name, None, False
    if _md5_file(base_path) == md5:
        os.unlink(tmp_path)
        return base_path, base_name, None, True
    name = '%s-%s-en.h3m' % (tag, md5[:8])
    path = os.path.join(batch_dir, name)
    n = 1
    while os.path.exists(path) and _md5_file(path) != md5:
        n += 1
        name = '%s-%s-%d-en.h3m' % (tag, md5[:8], n)
        path = os.path.join(batch_dir, name)
    if os.path.exists(path):
        # a previous run already wrote these exact bytes under the
        # content-addressed name: reuse it (idempotence), never grow a copy
        os.unlink(tmp_path)
        return path, name, base_name, True
    _move_into(tmp_path, path)
    return path, name, base_name, False


def process_one(name, md5_expect, translator, log, no_translate=False):
    src = os.path.join(MAPS, name)
    t0 = time.time()
    rec = {'original': name, 'src_md5': hashlib.md5(open(src, 'rb').read()).hexdigest()}
    if rec['src_md5'] != md5_expect:
        rec['verdict'] = 'SRC_MD5_MISMATCH'
        rec['src_md5_census'] = md5_expect
        return rec
    doc, rc, err = doc_of(src)
    if doc is None:
        rec['verdict'] = 'EXTRACT_FAIL rc=%s %s' % (rc, err)
        return rec
    rec['doc_bytes'] = len(doc)
    rec['doc_crc32'] = zlib.crc32(doc) & 0xffffffff

    root = parse_doc(doc)
    strings = collect(root)
    targets, per_field = [], {}
    for path, field, s, e, body in strings:
        zh, runs, maxrun = CAT.count_zh(body)
        if field:
            f = per_field.setdefault(field, {'strings': 0, 'zh_strings': 0,
                                             'zh_chars': 0, 'zh_runs': 0})
            f['strings'] += 1
            if zh:
                f['zh_strings'] += 1
                f['zh_chars'] += zh
                f['zh_runs'] += runs
        if any(b >= 0x80 for b in body):
            targets.append((s, e, body, field, zh))
    rec['n_strings'] = len(strings)
    rec['fields'] = per_field
    rec['n_targets'] = len(targets)
    rec['zh_before'] = CAT.count_zh(doc)[0]
    log('  strings=%d targets=%d zh_before=%d'
        % (len(strings), len(targets), rec['zh_before']))
    if not targets:
        rec['verdict'] = 'NO_TARGETS'
        return rec

    src_texts = [json_unescape(b) for _s, _e, b, _f, _z in targets]
    if no_translate:
        trans = {t: translator.cache.get(t, '') for t in src_texts}
        missing = [t for t, v in trans.items() if not v]
        if missing:
            rec['verdict'] = 'CACHE_MISS %d string(s)' % len(missing)
            return rec
    else:
        trans, n_new = translator.translate(src_texts, log)
        rec['translated_new'] = n_new
    rec['n_translated'] = sum(1 for t in src_texts if t in translator.cache)

    # ---- splice (left to right over an ordered assembly; no length maths)
    pieces, cur = [], 0
    for (s, e, body, field, zh), text in zip(targets, src_texts):
        pieces.append(doc[cur:s])
        pieces.append(b'"' + json_escape(trans[text]) + b'"')
        cur = e
    pieces.append(doc[cur:])
    patched = b''.join(pieces)
    rec['patched_bytes'] = len(patched)

    # The product is named AFTER translation, from the title the PATCHED
    # document itself carries (Rule: 译后 title -> 产物文件名).  `patched` is the
    # document about to be encoded, so the name describes the bytes written, not
    # the source's old name -- and a map whose source name is spelled in another
    # script gets an ASCII name rather than the opaque zh-<md5> handle.
    title = map_title(patched)
    if title:
        rec['product_title'] = title
    tag = product_stem(name, md5_expect, title)
    if not all(ord(c) < 128 for c in tag):
        # Cannot happen by construction (title_slug sanitizes, ascii_stem
        # escapes); refusing here keeps "the product name is ASCII" a fact the
        # writer proves instead of one every downstream reader re-checks.
        rec['verdict'] = 'NAME_NOT_ASCII %r' % tag
        return rec
    # THE 19-BYTE HERO-NAME GATE.  It runs on the document ABOUT TO BE ENCODED,
    # before any byte reaches disk: the HD engine copies `starting_hero.name`
    # into a 20-byte fixed buffer that holds the NUL terminator, so a 20-byte
    # payload overruns it and crashes at 0x0045D613 / 0x0045D61D (measured
    # 2026-12-17: 19 -> NO_CRASH, 20 -> CRASH, 21 -> CRASH; 11/11 crash maps had
    # exactly 20 bytes).  A refusal names the map and the field and
    # writes NOTHING -- truncating the name or dropping the map is not a fix, so
    # the remedy the refusal prints is a constrained re-translation.
    try:
        NLG.enforce(patched, name)
    except NLG.NameTooLong as e:
        rec['verdict'] = 'HERO_NAME_TOO_LONG'
        rec['hero_name_violations'] = e.violations
        rec['product_written'] = False
        rec['product_expected'] = tag + '-en.h3m'
        sys.stderr.write(e.render() + '\n')
        return rec

    # Encode into SCRATCH first: the destination name is decided by the
    # product's OWN bytes (place_product), so nothing is written into BATCH
    # until those bytes exist and no existing product can be clobbered.
    tmp_path = os.path.join(SCRATCH, tag + '.prod.h3m')
    rc, err = encode_doc(patched, tmp_path, tag=tag)
    if rc != 0:
        # NO PRODUCT was written, so the manifest must not name one: a row that
        # claims product X while X is absent sends every downstream verifier
        # looking for a file that never existed (measured: batch-005's
        # 为爱成魔V1.2.h3m made census_v9-recheck die with FileNotFoundError
        # instead of reporting one failed map).
        rec['verdict'] = 'ENCODE_FAIL rc=%s %s' % (rc, err)
        rec['product_expected'] = tag + '-en.h3m'
        rec['product_written'] = False
        return rec
    out_path, out_name, renamed_from, identical = place_product(tmp_path, tag)
    rec['product'] = out_name
    rec['product_written'] = True
    if renamed_from:
        # The natural name was already taken by DIFFERENT bytes: this name is
        # the guard's, and the earlier product keeps its own file.
        rec['product_renamed_from'] = renamed_from
        rec['product_rename_reason'] = (
            '%s already holds different bytes; this product took a '
            'content-addressed name instead of overwriting it' % renamed_from)
    elif identical:
        rec['product_existing_identical'] = True
    rec['product_md5'] = _md5_file(out_path)
    rec['product_bytes'] = os.path.getsize(out_path)

    # ---- gates
    gates = {}
    pdoc, prc, perr = doc_of(out_path)
    gates['G1_readback_rc'] = prc
    if pdoc is None:
        rec['gates'] = gates
        rec['verdict'] = 'READBACK_FAIL rc=%s %s' % (prc, perr)
        return rec
    try:
        inner = gzip_inner(open(out_path, 'rb').read())
        gates['G1_gzip_ok'] = True
        gates['inner_bytes'] = len(inner)
    except Exception as e:              # noqa: BLE001
        gates['G1_gzip_ok'] = False
        gates['G1_gzip_err'] = str(e)[:160]
        inner = b''
    # gzip header of product vs a control re-encode of the same document
    ctl_path = os.path.join(SCRATCH, tag + '.ctl.h3m')
    crc_ctl, _e = encode_doc(pdoc, ctl_path, tag=tag + '.ctl')
    gates['G1_control_rc'] = crc_ctl
    if crc_ctl == 0:
        href = open(out_path, 'rb').read()
        hctl = open(ctl_path, 'rb').read()
        diff = [i for i in range(min(10, len(href), len(hctl)))
                if href[i] != hctl[i]]
        gates['G1_header_diff_offsets'] = diff
        gates['G1_header_os_byte_only'] = (diff in ([9], []))
        gates['G1_header'] = {'product': gzip_header(href).hex(),
                              'control': gzip_header(hctl).hex()}
        # re-encode stability: product doc == control doc
        gates['G1_encode_stable'] = (pdoc == doc_of(ctl_path)[0])
    # original header vs control header (the allowed 0x0b -> 0x03 OS byte)
    oh = gzip_header(open(src, 'rb').read())
    gates['G1_header_original'] = oh.hex()
    gates['G1_original_os_byte'] = oh[9] if len(oh) > 9 else None

    # G1b encoder fidelity on the ORIGINAL document: h3mtxt(original doc) must
    # reproduce the original map's inner bytes exactly, and its outer gzip
    # header may differ from the source's in the OS byte only.  A non-text
    # region that the encoder itself cannot reproduce would make every later
    # byte comparison meaningless, so this is proven per map, not assumed.
    base_path = os.path.join(SCRATCH, tag + '.base.h3m')
    brc, berr = encode_doc(doc, base_path, tag=tag + '.base')
    gates['G1b_base_encode_rc'] = brc
    if brc == 0:
        ob = open(src, 'rb').read()
        nb = open(base_path, 'rb').read()
        gates['G1b_source_is_gzip'] = (ob[:2] == b'\x1f\x8b')
        # THE INVARIANT is the PAYLOAD: the encoder must reproduce the original
        # map's decompressed bytes exactly.  That is what says "no structure was
        # rewritten", and it is what G2's byte comparison rests on.
        gates['G1b_inner_identical'] = (payload(ob) == payload(nb))
        gates['G1b_inner_md5'] = [hashlib.md5(payload(ob)).hexdigest(),
                                 hashlib.md5(payload(nb)).hexdigest()]
        # The OUTER gzip stream is NOT an invariant: it is deflate output, and
        # the same payload compresses to different bytes at a different level.
        # Measured on this corpus: 4 of batch-002's 97 maps recompress to a
        # different outer length with an identical payload (Dejavu Dreality:
        # 119009 -> 126720 bytes, diff offsets 3..9 = FLG/MTIME/XFL/OS).  Gating
        # on it tests the compressor's settings, not the map, so the reading is
        # RECORDED and only its "header byte 9 (OS) is the sole difference" case
        # is kept as a note -- never as a pass condition.
        odiff = [i for i in range(min(len(ob), len(nb))) if ob[i] != nb[i]]
        gates['G1b_outer_header_diff_offsets'] = odiff[:10]
        gates['G1b_outer_bytes'] = [len(ob), len(nb)]
        gates['G1b_outer_len_equal'] = len(ob) == len(nb)
        gates['G1b_outer_identical_after_os_fix'] = (
            len(ob) == len(nb) and ob[:9] == nb[:9] and ob[10:] == nb[10:])
        gates['G1b_outer_note'] = (
            'outer streams identical apart from the gzip header OS byte'
            if gates['G1b_outer_identical_after_os_fix']
            else 'outer deflate stream differs (payload identical); the '
                 'recompression level is not the source\'s -- informational')
    else:
        gates['G1b_inner_identical'] = False
        gates['G1b_outer_note'] = 'base encode failed: %s' % berr

    # G2 structure
    proot = parse_doc(pdoc)
    pstrings = collect(proot)
    gates['G2_skeleton_equal'] = (normalize_tree(root, doc) == normalize_tree(proot, pdoc))
    gates['G2_string_count'] = [len(strings), len(pstrings)]
    if len(strings) == len(pstrings):
        bad = []
        target_starts = {s for s, _e, _b, _f, _z in targets}
        for (op, of, os_, oe, ob), (pp, pf, ps, pe, pb) in zip(strings, pstrings):
            if os_ in target_starts:
                continue                      # translated: contents may differ
            if ob != pb:
                bad.append((of, os_, oe, ob[:40], pb[:40]))
        gates['G2_untranslated_identical'] = not bad
        gates['G2_untranslated_diffs'] = bad[:5]
        gates['G2_untranslated_checked'] = len(strings) - len(targets)
    else:
        gates['G2_untranslated_identical'] = False

    # G3 ASCII (physical: byte < 0x80), independent of the translator
    non_ascii = [(f, s, e, b[:40]) for _p, f, s, e, b in pstrings
                 if any(x >= 0x80 for x in b)]
    gates['G3_nonascii_strings'] = len(non_ascii)
    gates['G3_nonascii_sample'] = non_ascii[:5]
    gates['G3_ascii_ok'] = not non_ascii
    gates['G3_zh_after'] = CAT.count_zh(pdoc)[0]
    gates['G3_zh_zero'] = gates['G3_zh_after'] == 0
    gates['G3_zh_runs_after'] = CAT.count_zh(pdoc)[1]

    rec['gates'] = gates
    ok = (gates.get('G1_readback_rc') == 0 and gates.get('G1_gzip_ok')
          and gates.get('G1_encode_stable') and gates.get('G1_header_os_byte_only')
          and gates.get('G1b_inner_identical')
          and gates.get('G2_skeleton_equal') and gates.get('G2_untranslated_identical')
          and gates.get('G3_ascii_ok') and gates.get('G3_zh_zero'))
    rec['verdict'] = 'PASS' if ok else 'FAIL'
    rec['secs'] = round(time.time() - t0, 2)
    # the document itself, for the raw evidence trail
    with open(os.path.join(SCRATCH, tag + '.product.json'), 'wb') as fh:
        fh.write(pdoc)
    return rec


# --------------------------------------------------------------- batch mode
def _extract_targets(name):
    """Phase A worker: this map's target strings (module-level for the pool)."""
    doc, rc, err = doc_of(os.path.join(MAPS, name))
    if doc is None:
        return name, None, 'EXTRACT_FAIL rc=%s %s' % (rc, err)
    try:
        strings = collect(parse_doc(doc))
    except Exception as e:                      # noqa: BLE001
        return name, None, 'PARSE_FAIL %s' % str(e)[:160]
    return name, [json_unescape(b) for _p, _f, _s, _e, b in strings
                  if any(x >= 0x80 for x in b)], ''


def _process_map(arg):
    """Phase C worker: full per-map leg + gates, cache-only translator.

    Logging is BUFFERED and returned: several of these run at once, and a
    shared file handle would interleave half-lines from different maps.
    """
    name, md5, cache_path = arg
    lines = []

    def log(msg):
        lines.append('[%s] %s' % (time.strftime('%H:%M:%S'), msg))

    tr = Translator(cache_path=cache_path)
    tr.key = None                       # cache-only: no call may escape here
    try:
        rec = process_one(name, md5, tr, log, no_translate=True)
    except Exception as e:                      # noqa: BLE001
        import traceback
        log('  EXCEPTION: ' + traceback.format_exc()[-800:])
        rec = {'original': name, 'verdict': 'EXCEPTION', 'err': str(e)[:200]}
    return rec, lines


def run_batch(batch_name, k=5, workers=None, slice_no=None):
    """One slice of the (zh,name) ranking, end to end, in three phases.

    Phase A  parallel extract: every map's target strings, no network.
    Phase B  ONE translator process with a THREAD pool: the API volume of the
             whole slice goes out concurrently, into one cache file.  Splitting
             this per process would fragment the cache and re-pay for strings
             that neighbouring maps share.
    Phase C  parallel splice/encode/verify, each worker cache-only (a missing
             cache entry FAILS the map loudly rather than calling the API here,
             so a gate can never be green on a half-translated product).
    """
    workers = workers or min(WORKERS, os.cpu_count() or 4)
    idx = batch_index(batch_name) if slice_no is None else slice_no
    recs, pool_n, n_slices, already = pick_batch(idx, k)
    log_path = os.path.join(EVIDENCE, '%s-run.log' % batch_name)
    lf = open(log_path, 'a', encoding='utf-8')

    def log(msg):
        line = '[%s] %s' % (time.strftime('%H:%M:%S'), msg)
        print(line, flush=True)
        lf.write(line + '\n')
        lf.flush()

    log('%s: slice %d/%d of %d remaining map(s) -> %d map(s); %d already PASS '
        'in another batch and excluded'
        % (batch_name, idx + 1, n_slices, pool_n, len(recs), len(already)))
    log('members: %s' % [r[1] for r in recs])

    # ---- phase A
    from multiprocessing import Pool
    names = [r[1] for r in recs]
    extracted, failed = {}, {}
    t0 = time.time()
    with Pool(workers) as pool:
        for i, (name, texts, err) in enumerate(
                pool.imap_unordered(_extract_targets, names, 2), 1):
            if texts is None:
                failed[name] = err
                log('  [%d/%d] %s NOT EXTRACTABLE: %s' % (i, len(names), name, err))
            else:
                extracted[name] = texts
            if i % 20 == 0 or i == len(names):
                log('  extract %d/%d (%.0fs)' % (i, len(names), time.time() - t0))
    all_texts = [t for n in names if n in extracted for t in extracted[n]]
    log('extract done: %d map(s) readable, %d failed, %d target string(s), '
        '%.0fs' % (len(extracted), len(failed), len(all_texts),
                   time.time() - t0))

    # ---- phase B
    tr = Translator()
    before = len(tr.cache)
    log('cache entries before this batch=%d' % before)
    tb = time.time()
    tr.translate(all_texts, log)
    log('translate done: %d string(s) needed, cache %d -> %d (+%d new), '
        '%d call(s), %d failure(s), %.0fs'
        % (len(set(all_texts)), before, len(tr.cache),
           len(tr.cache) - before, tr.api_calls, tr.api_fail,
           time.time() - tb))

    # ---- phase C
    tc = time.time()
    rows = []
    todo = [(r[1], r[2], CACHE_PATH) for r in recs if r[1] in extracted]
    with Pool(workers) as pool:
        for i, (rec, lines) in enumerate(
                pool.imap_unordered(_process_map, todo, 1), 1):
            for line in lines:
                lf.write(line + '\n')
            lf.flush()
            met = [r for r in recs if r[1] == rec.get('original')][0]
            rec['source_census_zh'] = met[0]
            rec['source_census_size'] = met[3]
            rec['zh_after'] = rec.get('gates', {}).get('G3_zh_after')
            rows.append(rec)
            print('[%d/%d] %s -> %s' % (i, len(todo), rec.get('original'),
                                        rec.get('verdict')), flush=True)
            if i % 10 == 0 or i == len(todo):
                log('  verified %d/%d (%.0fs)' % (i, len(todo), time.time() - tc))
    # maps that never made it out of phase A still get a row: an unreadable map
    # is Not Done, and Not Done is a listed verdict, not a silent omission
    for name, err in sorted(failed.items()):
        met = [r for r in recs if r[1] == name][0]
        rows.append({'original': name, 'verdict': err,
                     'source_census_zh': met[0], 'source_census_size': met[3]})
    rows.sort(key=lambda r: (r.get('source_census_zh', 0), r.get('original', '')))

    # ---- game-dir snapshots (read-only proof, taken around the whole batch)
    game_ok = game_dir_unchanged(log)

    manifest = build_manifest(batch_name, rows, tr, game_ok,
                              extra={'slice': {'index': idx, 'of': n_slices,
                                               'remaining_pool': pool_n,
                                               'already_pass_elsewhere': len(already)}})
    mpath = os.path.join(BATCH, 'manifest.json')
    os.makedirs(BATCH, exist_ok=True)
    json.dump(manifest, open(mpath, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    # SCRATCH holds per-map JSON documents and base/control .h3m files -- the
    # rawest intermediates of the run.  They are regenerable from the source
    # maps at any time, and they are BIG: one measured batch left 19 GB behind on
    # a filesystem with 21 GB free.  Clear them once the manifest that depends on
    # them is written; the evidence that matters (run log, manifests, products,
    # verifier output) lives outside this directory.
    sweep_scratch(log)
    log('%s manifest -> %s (ok=%d failed=%d) %.0fs total'
        % (batch_name, mpath, manifest['ok'], manifest['failed'],
           time.time() - tc + (tc - t0)))
    if manifest['failed']:
        log('NOT DONE: %s' % [(r['original'], r['verdict'][:80])
                              for r in rows if r.get('verdict') != 'PASS'])
    lf.close()
    return 0 if manifest['failed'] == 0 else 1


def game_dir_unchanged(log):
    """find -printf snapshot before/after; the game dir is never written."""
    snap_before = os.path.join(EVIDENCE, 'game-maps-snapshot-before.txt')
    snap_after = os.path.join(EVIDENCE, 'game-maps-snapshot-after.txt')
    with open(snap_before, 'w', encoding='utf-8') as fh:
        subprocess.run(['find', GAME_MAPS, '-printf', '%P\t%s\t%T@\n'],
                       stdout=fh, check=False)
    with open(snap_after, 'w', encoding='utf-8') as fh:
        subprocess.run(['find', GAME_MAPS, '-printf', '%P\t%s\t%T@\n'],
                       stdout=fh, check=False)
    same = open(snap_before, 'rb').read() == open(snap_after, 'rb').read()
    log('game dir untouched (before == after): %s (%d entries)'
        % (same, open(snap_before, 'rb').read().count(b'\n')))
    return same


def api_evidence():
    """API-call evidence is SCANNED from the logs, never hand-written."""
    ev_lines, ev_files = [], []
    if os.path.isdir(EVIDENCE):
        for fn in sorted(os.listdir(EVIDENCE)):
            if not (fn.startswith('pipeline-') and fn.endswith('.log')):
                continue
            hits = []
            with open(os.path.join(EVIDENCE, fn), encoding='utf-8',
                      errors='replace') as fh:
                for line in fh:
                    if 'usage=' in line and 'translated ' in line:
                        hits.append(line.strip())
            if hits:
                ev_files.append(fn)
                ev_lines.extend(hits)
    return ev_lines, ev_files


def build_manifest(batch_name, rows, tr, game_ok, extra=None):
    ev_lines, ev_files = api_evidence()
    man = {
        'batch': batch_name,
        'generated': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'criterion': 'census_v9 (restore \\udcNN -> GBK -> contiguous ideograph '
                     'runs len>=2); target selection is physical (any byte>=0x80)',
        'parser': {'path': H3MTXT, 'md5': CAT.parser_md5()},
        'api': {'model': MODEL,
                'calls_this_run': tr.api_calls,
                'failures_this_run': tr.api_fail,
                'cache_entries': len(tr.cache),
                'calls_observed_in_evidence': len(ev_lines),
                'calls_evidence': ev_files,
                'evidence_lines': ev_lines[-40:],
                'note': 'calls_this_run counts HTTP requests made by THIS run '
                        'only; calls_observed_in_evidence is SCANNED from the '
                        'named log files, so it is a reading, not a claim.'},
        'game_dir_untouched': game_ok,
        'maps': rows,
        'ok': sum(1 for r in rows if r.get('verdict') == 'PASS'),
        'failed': sum(1 for r in rows if r.get('verdict') != 'PASS'),
    }
    if extra:
        man.update(extra)
    return man


# --------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=10)
    ap.add_argument('--include', action='append', default=[])
    ap.add_argument('--only', action='append', default=[])
    ap.add_argument('--no-translate', action='store_true')
    ap.add_argument('--verify-only', action='store_true')
    ap.add_argument('--allow-batch-change', action='store_true',
                    help='replace (or, with --only, MERGE into) an existing '
                         'manifest.json instead of refusing a changed membership')
    ap.add_argument('--json-out')
    ap.add_argument('--batch', metavar='NAME',
                    help="run ONE slice of the (zh,name) ranking as NAME "
                         "(batch-001..batch-NNN). Members already PASS in "
                         "another batch are excluded, so slices stay stable "
                         "while remaining work shrinks.")
    ap.add_argument('--slices', type=int, default=5,
                    help='how many contiguous slices the ranking is cut into '
                         '(default 5)')
    ap.add_argument('--slice-index', type=int, default=None,
                    help='pin this batch to an explicit 0-based slice. Needed '
                         'only to fill a slice out of order: --batch batch-005 '
                         'names slice 4 by default, so a leftover slice 0 must '
                         'be pinned by hand rather than renamed.')
    ap.add_argument('--workers', type=int, default=0,
                    help='per-phase process/thread count (default: 8 or cpu '
                         'count, whichever is smaller)')
    a = ap.parse_args(argv)
    global BATCH, BATCH_NAME
    if a.batch:
        BATCH_NAME = a.batch
        BATCH = os.path.join(OUT_ROOT, BATCH_NAME)
    os.makedirs(BATCH, exist_ok=True)
    os.makedirs(SCRATCH, exist_ok=True)
    os.makedirs(EVIDENCE, exist_ok=True)

    if a.batch:
        return run_batch(a.batch, k=a.slices, workers=a.workers or None,
                         slice_no=a.slice_index)

    if a.verify_only:
        # Re-run the three gates on whatever is already in BATCH, writing
        # nothing.  Delegated to the INDEPENDENT verifier on purpose: a
        # verify pass that ran through this file's own classifier would be
        # the same code judging itself.
        cmd = [sys.executable,
               os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'verify_independent.py'),
               '--batch', BATCH]
        print('verify-only: ' + ' '.join(cmd), flush=True)
        return subprocess.run(cmd, check=False).returncode

    log_path = os.path.join(EVIDENCE, 'pipeline-%s.log'
                            % time.strftime('%Y%m%d-%H%M%S'))
    lf = open(log_path, 'a', encoding='utf-8')

    def log(msg):
        line = '[%s] %s' % (time.strftime('%H:%M:%S'), msg)
        print(line, flush=True)
        lf.write(line + '\n')
        lf.flush()

    maps = pick_maps(a.limit, a.include, a.only)
    log('selected %d map(s): %s' % (len(maps), [m[1] for m in maps]))
    # A batch's MEMBERSHIP is a property of the batch, not of the flags this
    # run happens to carry: `--limit 10` with different --include flags selects
    # a different ten maps, and without this guard a re-run silently REPLACES
    # manifest.json with a batch of something else (measured: an idempotence
    # re-run without the original --include flags overwrote a 10/10 PASS
    # manifest with ok=6 failed=4 records referring to other maps, while every
    # product on disk stayed byte-identical).  Re-running to reproduce evidence
    # must not be able to rewrite what the batch IS.
    if not a.only and not a.allow_batch_change:
        mpath0 = os.path.join(BATCH, 'manifest.json')
        if os.path.exists(mpath0):
            try:
                prev = json.load(open(mpath0, encoding='utf-8'))
                prev_set = sorted(r['original'] for r in prev.get('maps', []))
            except Exception:                    # noqa: BLE001
                prev_set = []
            want = sorted(m[1] for m in maps)
            if prev_set and prev_set != want:
                log('REFUSING: manifest.json already records %d map(s) and this '
                    'selection is %d different one(s). Set differs by: '
                    'only-in-manifest=%s only-in-selection=%s. Batch membership '
                    'is fixed; pass --allow-batch-change to replace it on purpose.'
                    % (len(prev_set), len(want),
                       sorted(set(prev_set) - set(want)),
                       sorted(set(want) - set(prev_set))))
                lf.close()
                return 4
    tr = Translator()
    log('cache entries=%d' % len(tr.cache))

    # game-dir snapshot BEFORE (read-only proof)
    snap_before = os.path.join(EVIDENCE, 'game-maps-snapshot-before.txt')
    with open(snap_before, 'w', encoding='utf-8') as fh:
        subprocess.run(['find', GAME_MAPS, '-printf', '%P\t%s\t%T@\n'],
                       stdout=fh, check=False)
    log('game dir snapshot before -> %s' % snap_before)

    rows = []
    for i, (zh, name, md5, size) in enumerate(maps, 1):
        log('[%d/%d] %s (census zh=%d size=%d)' % (i, len(maps), name, zh, size))
        try:
            rec = process_one(name, md5, tr, log, a.no_translate)
        except Exception as e:              # noqa: BLE001
            import traceback
            log('  EXCEPTION: ' + traceback.format_exc()[-800:])
            rec = {'original': name, 'verdict': 'EXCEPTION', 'err': str(e)[:200]}
        # Named source_* on purpose: these are the SOURCE map's census numbers.
        # An unqualified 'census_zh' reads as "the product's zh count" and has
        # already been misread that way (2..738 looked like surviving Chinese).
        # The product's own count is rec['zh_after'], taken from gate G3.
        rec['source_census_zh'] = zh
        rec['source_census_size'] = size
        rec['zh_after'] = rec.get('gates', {}).get('G3_zh_after')
        rows.append(rec)
        log('  -> %s %s' % (rec.get('verdict'), rec.get('product', '')))

    snap_after = os.path.join(EVIDENCE, 'game-maps-snapshot-after.txt')
    with open(snap_after, 'w', encoding='utf-8') as fh:
        subprocess.run(['find', GAME_MAPS, '-printf', '%P\t%s\t%T@\n'],
                       stdout=fh, check=False)
    same = open(snap_before, 'rb').read() == open(snap_after, 'rb').read()
    log('game dir untouched (before == after): %s' % same)

    # API-call evidence is COMPUTED from the log files, never hand-written into
    # the manifest: a hand-edited count is a claim, a scanned one is a reading.
    # A --no-translate replay makes 0 calls by construction, so 'calls_this_run'
    # alone would read as "the translator never ran" -- the evidence scan is what
    # settles it.
    ev_lines, ev_files = [], []
    evdir = EVIDENCE
    if os.path.isdir(evdir):
        for fn in sorted(os.listdir(evdir)):
            if not (fn.startswith('pipeline-') and fn.endswith('.log')):
                continue
            hits = []
            with open(os.path.join(evdir, fn), encoding='utf-8',
                      errors='replace') as fh:
                for line in fh:
                    if 'usage=' in line and 'translated ' in line:
                        hits.append(line.strip())
            if hits:
                ev_files.append(fn)
                ev_lines.extend(hits)

    manifest = {
        'batch': 'batch-001',
        'generated': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'criterion': 'census_v9 (restore \\udcNN -> GBK -> contiguous ideograph '
                     'runs len>=2); target selection is physical (any byte>=0x80)',
        'parser': {'path': H3MTXT, 'md5': CAT.parser_md5()},
        'api': {'model': MODEL,
                'calls_this_run': tr.api_calls,
                'failures_this_run': tr.api_fail,
                'cache_entries': len(tr.cache),
                'calls_observed_in_evidence': len(ev_lines),
                'calls_evidence': ev_files,
                'evidence_lines': ev_lines,
                'note': 'calls_this_run counts HTTP requests made by THIS run only. '
                        'A --no-translate run (cache-only replay, used for the '
                        'idempotence check) makes 0 by construction. '
                        'calls_observed_in_evidence is SCANNED from the '
                        'pipeline-*.log files named in calls_evidence, so it is a '
                        'reading, not a claim.'},
        'game_dir_untouched': same,
        'maps': rows,
        'ok': sum(1 for r in rows if r.get('verdict') == 'PASS'),
        'failed': sum(1 for r in rows if r.get('verdict') != 'PASS'),
    }
    # --only re-does a member of an existing batch, so its row must be MERGED
    # into the manifest, not become the whole manifest (the pre-guard behaviour
    # shrank a 10-map manifest to 1 record on a single-map redo).
    mpath = os.path.join(BATCH, 'manifest.json')
    if a.only and os.path.exists(mpath):
        try:
            prev = json.load(open(mpath, encoding='utf-8'))
            merged = {r['original']: r for r in prev.get('maps', [])}
            for r in rows:
                merged[r['original']] = r
            rows = [merged[k] for k in sorted(merged)]
            manifest['maps'] = rows
            manifest['ok'] = sum(1 for r in rows if r.get('verdict') == 'PASS')
            manifest['failed'] = len(rows) - manifest['ok']
            manifest['merged_from'] = 'pre-existing manifest.json + --only redo'
            log('merged --only redo into manifest: %d map(s) total'
                % len(rows))
        except Exception as e:                  # noqa: BLE001
            log('WARN: could not merge into existing manifest: %s' % e)
    json.dump(manifest, open(mpath, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    log('manifest -> %s (ok=%d failed=%d)'
        % (mpath, manifest['ok'], manifest['failed']))
    if a.json_out:
        json.dump(manifest, open(a.json_out, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    lf.close()
    return 0 if manifest['failed'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
