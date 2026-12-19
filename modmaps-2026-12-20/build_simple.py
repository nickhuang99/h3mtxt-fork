#!/usr/bin/env python3
"""Small edits to two simple maps (Hourglass 2.h3m, REBELS2.H3M) via h3mtxt JSON layer.
Only APPEND new objects; never modify existing objects/tiles/properties. Originals stay untouched.
  - Hourglass 2: open-sea features on level 0 water + 3 guarded Pandora boxes on land.
  - REBELS2    : open-sea features on level 1 water + 4 land goodies (3 guarded Pandora + 1 EVENT).
Placement rules: 3x3 free of existing objects; never within +-1 of players.main_town.coordinates;
new-vs-new Chebyshev gap >=3 (>=6 for goodies); guardians are small stacks (enemy small gradient).
"""
import copy, gzip, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
BACKUP = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)

def load(p):
    return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0:
        raise SystemExit('h3mtxt fail rc=%d %s -> %s: %s' % (r.returncode, a, b, r.stderr[:300]))
    return r.returncode

def payload(p):
    b = open(p, 'rb').read(2)
    return gzip.open(p, 'rb').read() if b == b'\x1f\x8b' else open(p, 'rb').read()

def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()

def army(pairs):
    out = [{'type': t, 'quantity': q} for t, q in pairs]
    out += [{'type': 255, 'quantity': 0}] * (7 - len(out))
    return out

def empty_event_props():
    return {
        'guardians': None,
        'experience': 0, 'spell_points': 0, 'morale': 0, 'luck': 0,
        'resources': {'wood': 0, 'mercury': 0, 'ore': 0, 'sulfur': 0, 'crystal': 0, 'gems': 0, 'gold': 0},
        'primary_skills': {'attack': 0, 'defense': 0, 'spell_power': 0, 'knowledge': 0},
        'secondary_skills': [], 'artifacts': [], 'spells': [], 'creatures': [],
        'unknown': [0] * 8,
    }

def build(src_name, out_name, seed, spec_):
    src = os.path.join(BACKUP, src_name)
    rnd = random.Random(seed)
    w = tempfile.mkdtemp(prefix='simple-')
    srcj = os.path.join(w, 'src.json')
    h3mtxt(src, srcj)
    j = load(srcj)
    W = j['basic_info']['map_size']; T = j['objects_templates']; tiles = j['tiles']
    Z = len(tiles) // (W * W)
    def terr(x, y, z): return tiles[z * W * W + y * W + x]['terrain_type']
    def road(x, y, z): return tiles[z * W * W + y * W + x]['road_type']
    def inb(x, y, z): return 0 <= x < W and 0 <= y < W and 0 <= z < Z

    occ = set()
    for o in j['objects']:
        c = o['coordinates']; occ.add((c['x'], c['y'], c['z']))
    main_towns = []
    for col, v in j['players'].items():
        mt = v.get('main_town') if isinstance(v, dict) else None
        if mt and mt.get('coordinates'):
            c = mt['coordinates']; main_towns.append({'color': col, 'x': c['x'], 'y': c['y'], 'z': c['z']})
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if inb(c['x'] + dx, c['y'] + dy, c['z']): occ.add((c['x'] + dx, c['y'] + dy, c['z']))

    def find(cls, defn=None):
        for i, t in enumerate(T):
            if t.get('object_class') == cls and (defn is None or (t.get('def') or '').lower() == defn.lower()):
                return i
        return None

    def ok_spot(x, y, z, water):
        if not inb(x, y, z) or x < 2 or y < 2 or x >= W - 2 or y >= W - 2: return False
        if (x, y, z) in occ: return False
        if water and terr(x, y, z) != 8: return False
        if not water and terr(x, y, z) in (8, 9): return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                xx, yy = x + dx, y + dy
                if (-1 <= x + dx <= W and -1 <= y + dy <= W and inb(xx, yy, z) and (xx, yy, z) in occ): return False
                if water and inb(xx, yy, z) and terr(xx, yy, z) != 8: return False
        return True

    placed = []  # dicts kind,x,y,z,tidx,props

    def take(n, water, gap, prefer_road=False, kind='x', only_level=None):
        cands = []
        for z in range(Z):
            if only_level is not None and z != only_level: continue
            for y in range(2, W - 2):
                for x in range(2, W - 2):
                    if ok_spot(x, y, z, water):
                        near = any(road(x + dx, y + dy, z) != 0 for dx, dy in ((0,0),(1,0),(-1,0),(0,1),(0,-1)))
                        cands.append((x, y, z, near))
        if prefer_road:
            cands = [c for c in cands if c[3]] + [c for c in cands if not c[3]]
        rnd.shuffle(cands)
        if prefer_road:
            # stable: sort so road-adjacent come first but shuffled within each group
            pass
        got = []
        for (x, y, z, near) in cands:
            if prefer_road and not near and len(cands) > 0:
                # allow fallback only after road-adjacent exhausted
                pass
            if (x, y, z) in occ: continue
            ok = True
            for p in placed:
                if p['z'] == z and max(abs(x - p['x']), abs(y - p['y'])) < gap:
                    ok = False; break
            if not ok: continue
            got.append((x, y, z)); occ.add((x, y, z))
            if len(got) == n: break
        return got

    # ---------- sea features ----------
    tc = spec_.get('sea', {})
    tpl_flot = find(29); tpl_sc = find(82); tpl_merm = find(52); tpl_surv = find(86)
    tpl_wrek = find(85); tpl_buoy = find(11); tpl_chest = find(101); tpl_res_wood = find(79, 'AVTwood0.def'); tpl_res_gold = find(79, 'AVTgold0.def')
    tpl_sea_mon = None
    for d in ('AVWelmw0.def', 'AVWglmg0.def', 'AVWgorx0.def'):
        # only accept sea creatures actually seen on water tiles in this map
        pass
    # find a class-54 template already used on water in this map (if any)
    for o in j['objects']:
        c = o['coordinates']
        if inb(c['x'], c['y'], c['z']) and terr(c['x'], c['y'], c['z']) == 8:
            if T[o['template_idx']].get('object_class') == 54:
                tpl_sea_mon = o['template_idx']; break
    sea_level = spec_.get('sea_level', None)
    added = []
    def add_simple(kind, idx, n, gap=3):
        if idx is None: return 0
        picks = take(n, True, gap, kind=kind, only_level=sea_level)
        for (x, y, z) in picks:
            placed.append({'kind': kind, 'x': x, 'y': y, 'z': z, 'tidx': idx, 'props': None})
        return len(picks)

    added.append(('flotsam', add_simple('flotsam', tpl_flot, tc.get('flotsam', 0), 2)))
    added.append(('seachest', add_simple('seachest', tpl_sc, tc.get('seachest', 0), 4)))
    added.append(('mermaid', add_simple('mermaid', tpl_merm, tc.get('mermaid', 0), 5)))
    added.append(('survivor', add_simple('survivor', tpl_surv, tc.get('survivor', 0), 5)))
    added.append(('shipwreck', add_simple('shipwreck', tpl_wrek, tc.get('shipwreck', 0), 5)))
    added.append(('buoy', add_simple('buoy', tpl_buoy, tc.get('buoy', 0), 6)))
    added.append(('chest', add_simple('chest', tpl_chest, tc.get('chest', 0), 5)))
    # floating resources: class 79 templates on water (same class as resource piles; only if map has them)
    n_res = tc.get('floating_resource', 0)
    if n_res and tpl_res_wood is not None:
        picks = take(n_res, True, 4, only_level=sea_level)
        for i, (x, y, z) in enumerate(picks):
            idx = tpl_res_gold if (i % 3 == 0 and tpl_res_gold is not None) else tpl_res_wood
            placed.append({'kind': 'floating_resource', 'x': x, 'y': y, 'z': z, 'tidx': idx,
                           'props': {'quantity': 0, 'unknown': [0, 0, 0, 0]}})
        added.append(('floating_resource', len(picks)))
    else:
        added.append(('floating_resource', 0))
    # sea monster: small stacks, quantity 2-4, disposition 4 (hostile)
    n_mon = tc.get('sea_monster', 0)
    if n_mon and tpl_sea_mon is not None:
        picks = take(n_mon, True, 7, only_level=sea_level)
        qtys = [2, 3, 4, 2, 3]
        for i, (x, y, z) in enumerate(picks):
            placed.append({'kind': 'sea_monster', 'x': x, 'y': y, 'z': z, 'tidx': tpl_sea_mon,
                           'props': {'absod_id': 0, 'quantity': qtys[i % len(qtys)], 'disposition': 4,
                                     'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}})
        added.append(('sea_monster', len(picks)))
    else:
        added.append(('sea_monster', 0))

    # ---------- land goodies: guarded Pandora boxes + EVENTs ----------
    pan_tpl = find(6); ev_tpl = find(26)
    goods = []
    for g in spec_.get('goodies', []):
        if g['type'] == 'pandora':
            if pan_tpl is None: continue
            props = empty_event_props()
            props['guardians'] = {'message': g['msg'], 'creatures': army(g['guard']), 'unknown': [0, 0, 0, 0]}
            props['experience'] = g['exp']
            props['resources']['gold'] = g['gold']
            props['artifacts'] = list(g.get('artifacts', []))
            goods.append(('pandora', pan_tpl, props, g))
        elif g['type'] == 'event':
            if ev_tpl is None: continue
            props = empty_event_props()
            props['guardians'] = {'message': g['msg'], 'unknown': [0, 0, 0, 0]}
            props['experience'] = g['exp']
            props['resources']['gold'] = g['gold']
            props['creatures'] = [{'type': t, 'quantity': q} for t, q in g.get('reward_creatures', [])]
            props['affected_players'] = {c: True for c in ('red', 'blue', 'tan', 'green', 'orange', 'purple', 'teal', 'pink')}
            props['applies_to_computer'] = 0
            props['cancel_after_first_visit'] = 1
            props['unknown2'] = [0, 0, 0, 0]
            goods.append(('event', ev_tpl, props, g))
    # place goodies on land, road-adjacent preferred, gap 6
    n_g = len(goods)
    cands = []
    for z in range(Z):
        for y in range(2, W - 2):
            for x in range(2, W - 2):
                if ok_spot(x, y, z, False):
                    near = any(road(x + dx, y + dy, z) != 0 for dx, dy in ((0,0),(1,0),(-1,0),(0,1),(0,-1)))
                    cands.append((0 if near else 1, rnd.random(), x, y, z))
    cands.sort()
    picks = []
    for (_, _, x, y, z) in cands:
        if any(p['z'] == z and max(abs(x - p['x']), abs(y - p['y'])) < 6 for p in placed): continue
        if any(pz == z and max(abs(x - px), abs(y - py)) < 6 for (px, py, pz) in picks): continue
        picks.append((x, y, z)); occ.add((x, y, z))
        if len(picks) == n_g: break
    for (kind, tidx, props, g), (x, y, z) in zip(goods, picks):
        placed.append({'kind': kind, 'x': x, 'y': y, 'z': z, 'tidx': tidx, 'props': props, 'meta': g})
    added.append(('goodies', len(picks)))

    # ---------- append ONLY ----------
    n_before = len(j['objects'])
    for p in placed:
        o = {'coordinates': {'x': p['x'], 'y': p['y'], 'z': p['z']}, 'template_idx': p['tidx'], 'unknown': [0, 0, 0, 0, 0]}
        if p['props'] is not None: o['properties'] = p['props']
        j['objects'].append(o)
    n_after = len(j['objects'])
    outj = os.path.join(w, 'out.json')
    open(outj, 'w', encoding='utf-8', errors='surrogateescape').write(json.dumps(j, ensure_ascii=False))
    out_h3m = os.path.join(HERE, out_name)
    rc_w = h3mtxt(outj, out_h3m)
    # read back + roundtrip
    rb_json = os.path.join(w, 'rb.json')
    rc_r = h3mtxt(out_h3m, rb_json)
    rb = load(rb_json)
    rt_h3m = os.path.join(w, 'rt.h3m')
    rc_rt = h3mtxt(rb_json, rt_h3m)
    rt_payload_same = payload(out_h3m) == payload(rt_h3m)
    md5_out = md5(out_h3m); md5_rt = md5(rt_h3m)
    orig_ok = (rb['objects'][:n_before] == load(srcj)['objects'])
    # main_town hit check on added coords
    mt_hits = []
    for p in placed:
        for m in main_towns:
            if p['z'] == m['z'] and abs(p['x'] - m['x']) <= 1 and abs(p['y'] - m['y']) <= 1:
                mt_hits.append((p['kind'], p['x'], p['y'], p['z'], m['color']))
    # duplicate / collision with existing coords check
    exist = set()
    for o in load(srcj)['objects']:
        c = o['coordinates']; exist.add((c['x'], c['y'], c['z']))
    coord_hits = [(p['kind'], p['x'], p['y'], p['z']) for p in placed if (p['x'], p['y'], p['z']) in exist]
    rep = {
        'file': out_name, 'src': src, 'src_md5': md5(src), 'seed': seed,
        'map_size': W, 'levels': Z,
        'h3mtxt_rc': {'write': rc_w, 'readback': rc_r, 'roundtrip_write': rc_rt},
        'md5_out': md5_out, 'md5_roundtrip': md5_rt, 'md5_match': md5_out == md5_rt,
        'roundtrip_payload_identical': rt_payload_same,
        'bytes': os.path.getsize(out_h3m),
        'objects_before': n_before, 'objects_after': n_after, 'objects_readback': len(rb['objects']),
        'orig_objects_intact': orig_ok,
        'main_towns': main_towns, 'main_town_hits_in_added': mt_hits,
        'collisions_with_existing_coords': coord_hits,
        'added_counts': dict(added),
        'added': [{'kind': p['kind'], 'x': p['x'], 'y': p['y'], 'z': p['z'],
                   'tpl': p['tidx'], 'tpl_def': T[p['tidx']].get('def'), 'tpl_class': T[p['tidx']].get('object_class'),
                   **(p.get('meta') or {})} for p in placed],
    }
    json.dump(rep, open(os.path.join(HERE, out_name + '.report.json'), 'w'), indent=1, ensure_ascii=False)
    print(out_name, 'md5', md5_out, 'rt_md5', md5_rt, 'md5_match', md5_out == md5_rt, 'payload_same', rt_payload_same,
          'rc', rc_w, rc_r, rc_rt, 'objs', n_before, '->', n_after, 'orig_ok', orig_ok,
          'mt_hits', len(mt_hits), 'coord_hits', len(coord_hits), 'added', dict(added), flush=True)
    return rep

SPECS = {
    'Hourglass 2.h3m': dict(
        out='Hourglass_2_mod1.h3m', seed=20261220, sea_level=0,
        sea={'flotsam': 20, 'seachest': 8, 'mermaid': 4, 'survivor': 4, 'shipwreck': 4, 'buoy': 3, 'chest': 6, 'floating_resource': 0, 'sea_monster': 0},
        goodies=[
            dict(type='pandora', msg='A sealed vault of the border wardens. Break their watch and claim what the old lords left.',
                 guard=[(41, 2), (27, 3)], exp=1500, gold=500, artifacts=[36]),
            dict(type='pandora', msg='The guardians of the cache do not intend to share it.',
                 guard=[(25, 3), (21, 2)], exp=2000, gold=600, artifacts=[]),
            dict(type='pandora', msg='A hum rises from the box. The keepers are old, but they still bite.',
                 guard=[(51, 2), (37, 2)], exp=2500, gold=800, artifacts=[98]),
        ],
    ),
    'REBELS2.H3M': dict(
        out='REBELS2_mod1.h3m', seed=20261221, sea_level=1,
        sea={'flotsam': 20, 'seachest': 8, 'mermaid': 0, 'survivor': 0, 'shipwreck': 0, 'buoy': 0, 'chest': 0, 'floating_resource': 6, 'sea_monster': 4},
        goodies=[
            dict(type='pandora', msg='A warden vault of the old campaign. The guards are few, the reward is not.',
                 guard=[(41, 2), (27, 3)], exp=1500, gold=500, artifacts=[36]),
            dict(type='pandora', msg='The box is sealed. The keepers will not let you pass without a fight.',
                 guard=[(25, 3), (21, 2)], exp=2000, gold=600, artifacts=[]),
            dict(type='pandora', msg='A relic cache - guarded by what remains of the border patrol.',
                 guard=[(51, 2), (37, 2)], exp=2500, gold=800, artifacts=[98]),
            dict(type='event', msg='A travelling merchant leaves a purse of gold and a band of free swords to whoever frees the road.',
                 exp=1000, gold=800, reward_creatures=[(16, 8), (17, 2)]),
        ],
    ),
}

if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    for name, sp in SPECS.items():
        if which != 'all' and which not in name:
            continue
        build(name, sp['out'], sp['seed'], sp)
