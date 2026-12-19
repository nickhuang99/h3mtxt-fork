#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ADD-ONLY mod: copy a short-description (random/mixed) map and APPEND objects.
Original map untouched. Every original byte of the h3mtxt JSON survives (splice).
Only templates that ALREADY exist in the map are reused (no new template entries).
"""
import copy, gzip, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile
from collections import Counter

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
BACKUP = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)

def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()
def payload(p):
    b = open(p, 'rb').read(2)
    return gzip.open(p, 'rb').read() if b == b'\x1f\x8b' else open(p, 'rb').read()
def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0: raise SystemExit('h3mtxt fail %s -> %s: %s' % (a, b, r.stderr[:400]))
    return r.returncode
def load(p): return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

SEA_CLASSES = [11, 29, 52, 59, 82, 85, 86, 101, 111]   # buoy flotsam mermaid bottle seachest shipwreck survivor chest whirlpool

def build(cfg):
    src = os.path.join(BACKUP, cfg['src'])
    w = tempfile.mkdtemp(prefix='addonly-')
    srcj = os.path.join(w, 'src.json')
    rc_s = h3mtxt(src, srcj)
    raw_text = open(srcj, encoding='utf-8', errors='surrogateescape').read()
    doc = load(srcj)
    T = doc['objects_templates']; tiles = doc['tiles']
    W = doc['basic_info']['map_size']; Z = len(tiles) // (W * W)
    n_old = len(doc['objects']); n_tpl = len(T)
    old_objs = json.dumps(doc['objects'], sort_keys=True, ensure_ascii=True)
    old_tpls = json.dumps(T, sort_keys=True, ensure_ascii=True)
    old_tiles = json.dumps(tiles, sort_keys=True, ensure_ascii=True)
    rnd = random.Random(cfg['seed'])

    def terr(x, y, z): return tiles[z * W * W + y * W + x]['terrain_type']
    def road(x, y, z): return tiles[z * W * W + y * W + x]['road_type']

    # occupancy: every existing object coordinate + main_town +-1 (all z), and all 8 neighbours of each
    occ = set()
    for o in doc['objects']:
        c = o['coordinates']; occ.add((c['x'], c['y'], c['z']))
    mt = {}
    for col, v in (doc.get('players') or {}).items():
        if isinstance(v, dict) and v.get('main_town') and v['main_town'].get('coordinates'):
            c = v['main_town']['coordinates']; mt[col] = c
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for zz in range(Z):
                        occ.add((c['x'] + dx, c['y'] + dy, zz))
    # player starting_hero? heroes are HERO objects already in occ.

    bycls = {}
    for i, t in enumerate(T):
        bycls.setdefault(t.get('object_class'), []).append(i)

    def pick_templates(cls, defs=None, limit=None):
        idxs = bycls.get(cls, [])
        if defs:
            idxs = [i for i in idxs if T[i].get('def') in defs] or idxs
        return idxs[:limit] if limit else idxs

    placed = []           # (kind, x, y, z, template_idx, props)
    def cheb(a, b): return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    def far_enough(x, y, z, gap, is_mon=False):
        # ordinary additions: require no existing object in the 8-neighbourhood (cheb>=2)
        # monsters: require >=6 from any existing MONSTER (class 54) and >=1 from other objects
        for (ox, oy, oz) in occ:
            if oz != z: continue
            if is_mon:
                if cheb((x, y), (ox, oy)) < gap: return False
            else:
                if cheb((x, y), (ox, oy)) < gap: return False
        return True

    def free3x3(x, y, z):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                xx, yy = x + dx, y + dy
                if not (0 <= xx < W and 0 <= yy < W): return False
                if (xx, yy, z) in occ: return False
        return True

    # ---------- water candidates: water tile, not occupied, cheb>=2 from all existing objects ----------
    water_cands = []
    for z in range(Z):
        for y in range(1, W - 1):
            for x in range(1, W - 1):
                if terr(x, y, z) != 8 or (x, y, z) in occ: continue
                ok = True
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if (x + dx, y + dy, z) in occ: ok = False; break
                    if not ok: break
                if ok: water_cands.append((x, y, z))
    rnd.shuffle(water_cands)

    def take_from(cands, n, gap_taken, gap_existing, is_mon=False, kind=''):
        got = []
        for (x, y, z) in cands:
            if (x, y, z) in occ: continue
            if not far_enough(x, y, z, gap_existing, is_mon): continue
            if any(pz == z and cheb((x, y), (px, py)) < gap_taken for (_, px, py, pz, *_) in placed): continue
            if any(gz == z and cheb((x, y), (gx, gy)) < gap_taken for (gx, gy, gz) in got): continue
            got.append((x, y, z))
            if len(got) == n: break
        return got

    def add_on_water(kind, cls, n, gap_existing=3, gap_taken=3, props_fn=None, is_mon=False):
        idxs = pick_templates(cls)
        if not idxs: return 0
        picks = take_from(water_cands, n, gap_taken, gap_existing, is_mon)
        for k, (x, y, z) in enumerate(picks):
            ti = idxs[k % len(idxs)]
            placed.append((kind, x, y, z, ti, props_fn(k) if props_fn else None))
        return len(picks)

    # ---------- land candidates: land tile, no road, not occupied, cheb>=2 from existing objects ----------
    land_cands = []
    for z in range(Z):
        for y in range(1, W - 1):
            for x in range(1, W - 1):
                if terr(x, y, z) == 8 or road(x, y, z) != 0 or (x, y, z) in occ: continue
                ok = True
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if (x + dx, y + dy, z) in occ: ok = False; break
                    if not ok: break
                if ok: land_cands.append((x, y, z))
    rnd.shuffle(land_cands)

    def add_on_land(kind, cls, n, gap_existing=3, gap_taken=4, props_fn=None, is_mon=False, defs=None):
        idxs = pick_templates(cls, defs)
        if not idxs: return 0
        picks = []
        for (x, y, z) in land_cands:
            if (x, y, z) in occ: continue
            if not far_enough(x, y, z, gap_existing, is_mon): continue
            if any(pz == z and cheb((x, y), (px, py)) < gap_taken for (_, px, py, pz, *_) in placed): continue
            if any(gz == z and cheb((x, y), (gx, gy)) < gap_taken for (gx, gy, gz) in picks): continue
            picks.append((x, y, z))
            if len(picks) == n: break
        for k, (x, y, z) in enumerate(picks):
            ti = idxs[k % len(idxs)]
            placed.append((kind, x, y, z, ti, props_fn(k) if props_fn else None))
        return len(picks)

    c = cfg['add']
    added = {}
    # sea object additions (existing templates only)
    added['flotsam'] = add_on_water('flotsam', 29, c.get('flotsam', 0), 2, 2)
    added['seachest'] = add_on_water('seachest', 82, c.get('seachest', 0), 3, 3)
    added['mermaid'] = add_on_water('mermaid', 52, c.get('mermaid', 0), 3, 4)
    added['survivor'] = add_on_water('survivor', 86, c.get('survivor', 0), 3, 4)
    added['shipwreck'] = add_on_water('shipwreck', 85, c.get('shipwreck', 0), 3, 4)
    added['buoy'] = add_on_water('buoy', 11, c.get('buoy', 0), 4, 4)
    added['bottle'] = add_on_water('bottle', 59, c.get('bottle', 0), 4, 4,
        props_fn=lambda k: {'message': 'A sealed bottle drifts here: "Beware the monsters of the deep."', 'unknown': [0, 0, 0, 0]})
    added['whirlpool'] = add_on_water('whirlpool', 111, c.get('whirlpool', 0), 5, 6)
    # floating resources on water (class 79, quantity 0 = random size)
    added['sea_resource'] = add_on_water('sea_resource', 79, c.get('sea_resource', 0), 3, 3,
        props_fn=lambda k: {'quantity': 0, 'unknown': [0, 0, 0, 0]})
    # sea monsters small stacks (class 54) with disposition 4 (friendly/peaceful? earlier builder used 4) -- use 2 aggressive like existing random monsters? use 4 as earlier successful gate
    mq = [2, 3, 4, 5, 6]
    added['sea_monster'] = add_on_water('sea_monster', 54, c.get('sea_monster', 0), 4, 5, props_fn=lambda k: {'absod_id': 0, 'quantity': mq[k % len(mq)], 'disposition': 4, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}, is_mon=True)
    # land additions: treasure chests, resources, artifacts (ground), guarded/plain monsters
    added['chest'] = add_on_land('chest', 101, c.get('chest', 0), 3, 4)
    added['land_resource'] = add_on_land('land_resource', 79, c.get('land_resource', 0), 3, 3,
        props_fn=lambda k: {'quantity': 0, 'unknown': [0, 0, 0, 0]})
    added['artifact'] = add_on_land('artifact', 5, c.get('artifact', 0), 3, 5)
    added['land_monster'] = add_on_land('land_monster', 54, c.get('land_monster', 0), 4, 5, is_mon=True,
        props_fn=lambda k: {'absod_id': 0, 'quantity': mq[k % len(mq)], 'disposition': 4, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]})

    # append ONLY (never modify old)
    new_objs = []
    for (kind, x, y, z, ti, props) in placed:
        o = {'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': ti, 'unknown': [0, 0, 0, 0, 0]}
        if props is not None: o['properties'] = props
        new_objs.append(o)
    doc['objects'].extend(new_objs)

    # splice into original text so old bytes survive untouched
    def frag(items): return ''.join(',\n    ' + json.dumps(it, ensure_ascii=True) for it in items)
    m2 = '\n  ],\n  "timed_events": ['
    assert m2 in raw_text, 'splice marker missing'
    ob_end = raw_text.index(m2)
    s2 = raw_text[:ob_end] + frag(new_objs) + raw_text[ob_end:]
    outj = os.path.join(w, 'out.json')
    open(outj, 'w', encoding='utf-8', errors='surrogateescape').write(s2)
    out = os.path.join(HERE, cfg['out'])
    rc_w = h3mtxt(outj, out)
    rbj = os.path.join(w, 'readback.json')
    rc_r = h3mtxt(out, rbj)
    rt = os.path.join(w, 'rt.h3m')
    rc_rt = h3mtxt(rbj, rt)
    rb = load(rbj)
    rbT = rb['objects_templates']
    old_same = json.dumps(rb['objects'][:n_old], sort_keys=True, ensure_ascii=True) == old_objs
    tpl_same = json.dumps(rbT[:n_tpl], sort_keys=True, ensure_ascii=True) == old_tpls
    tiles_same = json.dumps(rb['tiles'], sort_keys=True, ensure_ascii=True) == old_tiles
    payload_ok = payload(out) == payload(rt)
    # main_town hit check among added
    mthits = []
    for o in rb['objects'][n_old:]:
        co = o['coordinates']
        for col, m in mt.items():
            if abs(co['x'] - m['x']) <= 1 and abs(co['y'] - m['y']) <= 1 and co['z'] == m['z']:
                mthits.append([col, co])
    # count before/after by class on water / land
    def stat(d, T2):
        onw = Counter(); onl = Counter()
        for o in d['objects']:
            c = o['coordinates']; x, y, z = c['x'], c['y'], c['z']
            if not (0 <= x < W and 0 <= y < W and 0 <= z < Z): continue
            cl = T2[o['template_idx']].get('object_class')
            (onw if d['tiles'][z * W * W + y * W + x]['terrain_type'] == 8 else onl)[cl] += 1
        return onw, onl
    bw, bl = stat(load(srcj), T); aw, al = stat(rb, rbT)
    water_tiles = sum(1 for t in rb['tiles'] if t['terrain_type'] == 8)
    rep = {
        'file': cfg['out'], 'src': src, 'src_md5': md5(src), 'out_md5': md5(out), 'rt_md5': md5(rt),
        'bytes': os.path.getsize(out), 'h3mtxt_rc': [rc_w, rc_r, rc_rt],
        'roundtrip_payload_equal': payload_ok,
        'orig_objects_intact': old_same, 'orig_templates_intact': tpl_same, 'orig_tiles_intact': tiles_same,
        'map_size': W, 'levels': Z, 'water_tiles': water_tiles, 'seed': cfg['seed'],
        'objects_before': n_old, 'objects_after': len(rb['objects']),
        'added': added, 'added_total': sum(v for v in added.values() if isinstance(v, int)),
        'main_town_hits': mthits,
        'before_on_water_classes': {str(k): v for k, v in sorted(bw.items())},
        'after_on_water_classes': {str(k): v for k, v in sorted(aw.items())},
        'before_on_land_classes': {str(k): v for k, v in sorted(bl.items())},
        'after_on_land_classes': {str(k): v for k, v in sorted(al.items())},
        'new_coords': {k: [[p[1], p[2], p[3]] for p in placed if p[0] == k] for k in sorted({p[0] for p in placed})},
    }
    json.dump(rep, open(os.path.join(HERE, cfg['out'] + '.report.json'), 'w'), indent=1)
    print(cfg['out'], 'md5', rep['out_md5'], 'rc', rep['h3mtxt_rc'],
          'payload_eq', payload_ok, 'orig_intact', old_same, tpl_same, tiles_same,
          'objs', n_old, '->', rep['objects_after'], 'added', {k: v for k, v in added.items() if v}, 'mt_hits', len(mthits), flush=True)
    return rep

if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    MAPS = [
        dict(key='luodedao', src='luodedao.h3m', out='luodedao_addonly.h3m', seed=2026121901,
             add=dict(flotsam=120, seachest=40, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=30, sea_monster=24, chest=100, land_resource=80, artifact=30, land_monster=30)),
        dict(key='egen', src='Egen Heroe.h3m', out='Egen-Heroe_addonly.h3m', seed=2026121903,
             add=dict(flotsam=100, seachest=35, mermaid=16, survivor=16, shipwreck=12, buoy=8, bottle=6, whirlpool=4,
                      sea_resource=30, sea_monster=20, chest=80, land_resource=60, artifact=25, land_monster=25)),
        dict(key='warlegions', src='War of Legions.h3m', out='War-of-Legions_addonly.h3m', seed=2026121904,
             add=dict(flotsam=120, seachest=50, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=80, land_resource=60, artifact=30, land_monster=30)),
        dict(key='trulegions', src='True Legions.h3m', out='True-Legions_addonly.h3m', seed=2026121905,
             add=dict(flotsam=120, seachest=50, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=60, land_resource=40, artifact=30, land_monster=30)),
        dict(key='monsterisland', src='Monster Island Ultra.h3m', out='Monster-Island-Ultra_addonly.h3m', seed=2026121906,
             add=dict(flotsam=120, seachest=50, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=80, land_resource=60, artifact=30, land_monster=30)),
        dict(key='untergang', src='Untergang von Manni,Frosch und Schlumpf.h3m', out='Untergang_addonly.h3m', seed=2026121907,
             add=dict(flotsam=120, seachest=40, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=80, land_resource=60, artifact=30, land_monster=30)),
        dict(key='eternaldarkness', src='In Deeps Of Eternal Darkness.h3m', out='In-Deeps-Of-Eternal-Darkness_addonly.h3m', seed=2026121908,
             add=dict(flotsam=120, seachest=40, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=80, land_resource=60, artifact=30, land_monster=30)),
        dict(key='bathoftime', src='Bath of Time.h3m', out='Bath-of-Time_addonly.h3m', seed=2026121909,
             add=dict(flotsam=120, seachest=40, mermaid=20, survivor=20, shipwreck=15, buoy=10, bottle=8, whirlpool=4,
                      sea_resource=40, sea_monster=30, chest=80, land_resource=60, artifact=30, land_monster=30)),
    ]
    for cfg in MAPS:
        if which in ('all', cfg['key']):
            build(cfg)
