#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append-only sea features + guarded Pandora boxes + reward EVENTs for 3 XL historical maps.

Sources are copied read-only from Maps-FULL-backup-20261218-2052 and never written.
Assembly: the additions are spliced into the ORIGINAL h3mtxt JSON text so every byte
of the original document survives untouched (old objects/templates/tiles unchanged).
templates: reuse the map's own objects_templates; the only template ever appended is
a verbatim copy of the map's own class-6 Pandora template shape (AVA0128.def) when
the map has none (Middle Earth 4 has 0 class-6 templates -> documented exception).
"""
import copy, gzip, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile
from collections import Counter

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
WORK = os.path.join(HERE, 'work')
spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)
W = 144
SEA_CLASSES = {11, 29, 52, 59, 82, 85, 86, 101, 111}

# verbatim copy of the Panda box template carried by Middle Earth / LOTR (AVA0128.def, class 6)
PANDORA_TEMPLATE = {"def": "AVA0128.def", "passability": [255, 255, 255, 255, 255, 127],
                    "actionability": [0, 0, 0, 0, 0, 128], "allowed_landscapes": [255, 1],
                    "landscape_group": [1, 0], "object_class": 6, "object_subclass": 0,
                    "object_group": 4, "is_ground": 0, "unknown": [0] * 16}
ALL8 = ('red', 'blue', 'tan', 'green', 'orange', 'purple', 'teal', 'pink')

PAN_SPECS = [
    ([(13, 2), (27, 2)], "The wardens fall; the old vault opens. Take what the lords left behind.", 8000, 4000, [36], (41, 4)),
    ([(37, 3), (25, 4)], "A sealed cache. The guardians will not let you pass without a fight.", 10000, 5000, [98], (79, 3)),
    ([(51, 2), (65, 2)], "Scouts' cache - guarded by what remains of the border patrol.", 6000, 3000, [], (13, 5)),
    ([(83, 2)], "The box hums with power. Break its seal and claim the reward.", 12000, 6000, [123], (65, 4)),
    ([(41, 1), (95, 2)], "A vault of the deep. The keepers are old, but they still bite.", 10000, 5000, [92], (133, 2)),
    ([(13, 2), (51, 1)], "The last gift of the renegade mage - guarded, as everything here is.", 8000, 4000, [115], (115, 6)),
]
EVENT_SPECS = [
    ("Merchant's purse", "A travelling merchant leaves a purse of gold for whoever frees the road.", {"gold": 2000}, 500, [], [], []),
    ("Old battlefield", "Crates of ore and wood from the last war still lie here.", {"ore": 6, "wood": 6, "gold": 500}, 0, [], [], []),
    ("Mercenaries' bargain", "A band of free swords joins you for a share of the loot.", {}, 1000, [], [], [(37, 4)]),
    ("Seer's blessing", "A wandering seer teaches a new spell before moving on.", {}, 1000, [], [41], []),
    ("Tactician's lesson", "A retired general teaches the finer points of leadership.", {}, 1500, [{"type": 7, "level": 2}], [], []),
]

MAPS = [
    dict(key='ME', src='Middle Earth.h3m', out='Middle-Earth-sea-surprise.h3m', seed=20261220,
         counts=dict(flotsam=60, seachest=18, mermaid=8, survivor=8, shipwreck=8, buoy=6, bottle=4, resource=20, monster=6),
         monsters=['AVWelma0.def', 'AVWelme0.def', 'AVWelmf0.def'], pandora=6, events=5),
    dict(key='ME4', src='Middle Earth 4.h3m', out='Middle-Earth-4-sea-surprise.h3m', seed=20261221,
         counts=dict(flotsam=60, seachest=18, mermaid=8, survivor=8, shipwreck=8, buoy=6, resource=20, monster=6),
         monsters=['AVWelmw0.def', 'AVWelme0.def', 'AVWelfw0.def', 'AVWicee.def', 'AVWstorm.def'], pandora=6, events=5),
    dict(key='LOTR', src='Lord of the Rings 3.0.h3m', out='LOTR-3.0-sea-surprise.h3m', seed=20261222,
         counts=dict(flotsam=15, seachest=4, mermaid=3, survivor=4, shipwreck=4, buoy=3, resource=6, bottle=2, monster=3),
         monsters=['AVWicee.def', 'AVWelmw0.def', 'AVWstorm.def', 'AVWcdrg.def'], pandora=5, events=4),
]

def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()
def payload(p):
    b = open(p, 'rb').read(2)
    return gzip.open(p, 'rb').read() if b == b'\x1f\x8b' else open(p, 'rb').read()
def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0: raise SystemExit('h3mtxt fail %s -> %s: %s' % (a, b, r.stderr[:400]))
    return r.returncode
def load(p): return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

def stack(pairs):
    out = [{"type": t, "quantity": q} for t, q in pairs]
    while len(out) < 7: out.append({"type": -1, "quantity": 0})
    return out[:7]

def event_base():
    return {"guardians": None, "experience": 0, "spell_points": 0, "morale": 0, "luck": 0,
            "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": 0},
            "primary_skills": {"attack": 0, "defense": 0, "spell_power": 0, "knowledge": 0},
            "secondary_skills": [], "artifacts": [], "spells": [], "creatures": [],
            "unknown": [0] * 8}

def build(cfg):
    src = os.path.join(SRC_DIR, cfg['src'])
    srcj = os.path.join(WORK, cfg['key'] + '.src.json')
    rc_src = h3mtxt(src, srcj)
    raw_text = open(srcj, encoding='utf-8', errors='surrogateescape').read()
    doc = load(srcj)
    T = doc['objects_templates']; tiles = doc['tiles']
    n_old = len(doc['objects']); n_tpl_old = len(T)
    old_objs_sig = json.dumps(doc['objects'][:n_old], sort_keys=True, ensure_ascii=True)
    old_tpls_sig = json.dumps(T[:n_tpl_old], sort_keys=True, ensure_ascii=True)
    old_tiles_sig = json.dumps(tiles, sort_keys=True, ensure_ascii=True)
    rnd = random.Random(cfg['seed'])

    def terr(x, y, z): return tiles[z * W * W + y * W + x]['terrain_type']

    occ = set()
    for o in doc['objects']:
        c = o['coordinates']
        if 0 <= c['x'] < W and 0 <= c['y'] < W and 0 <= c['z'] < 2: occ.add((c['x'], c['y'], c['z']))
    main_towns = {}
    for col, v in doc['players'].items():
        mt = v.get('main_town') if isinstance(v, dict) else None
        if mt and mt.get('coordinates'):
            c = mt['coordinates']; main_towns[col] = c
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for zz in (0, 1):
                        xx, yy = c['x'] + dx, c['y'] + dy
                        if 0 <= xx < W and 0 <= yy < W: occ.add((xx, yy, zz))

    def find(cls, defhint=None):
        for i, t in enumerate(T):
            if t.get('object_class') == cls and (defhint is None or t.get('def') == defhint):
                return i
        return None

    # ---- baseline statistics (before) ----
    def water_stats(d):
        w = sum(1 for t in d['tiles'] if t['terrain_type'] == 8)
        tt = d['objects_templates']; sea = Counter(); mon = 0; outr = 0
        for o in d['objects']:
            c = o['coordinates']
            if not (0 <= c['x'] < W and 0 <= c['y'] < W and 0 <= c['z'] < 2): outr += 1; continue
            if d['tiles'][c['z'] * W * W + c['y'] * W + c['x']]['terrain_type'] == 8:
                cls = tt[o['template_idx']]['object_class']
                if cls in SEA_CLASSES: sea[cls] += 1
                elif cls == 54: mon += 1
        return {'water_tiles': w, 'sea_feature_objects': sum(sea.values()),
                'sea_by_class': {str(k): v for k, v in sorted(sea.items())}, 'monsters_on_water': mon,
                'density_per_1000_sea_feature': round(sum(sea.values()) / w * 1000, 1),
                'density_per_1000_with_monsters': round((sum(sea.values()) + mon) / w * 1000, 1),
                'out_of_range_objects_untouched': outr}
    before = water_stats(doc)
    # ---- templates (reuse map's own; append Pandora template ONLY if absent) ----
    tpl_added = []
    tpl = {}
    tpl['flotsam'] = find(29); tpl['seachest'] = find(82); tpl['mermaid'] = find(52)
    tpl['survivor'] = find(86)
    tpl['shipwreck'] = [i for i in (find(85, 'AVAwrek0.def'), find(85, 'AVAwre20.def')) if i is not None] or [find(85)]
    tpl['shipwreck'] = [i for i in tpl['shipwreck'] if i is not None]
    tpl['buoy'] = find(11); tpl['bottle'] = find(59)
    res_tpls = []
    for d in ('AVTwood0.def', 'AVTore0.def', 'AVTmerc0.def', 'AVTsulf0.def', 'AVTgems0.def', 'AVTcrys0.def', 'AVTgold0.def'):
        i = find(79, d)
        if i is not None: res_tpls.append(i)
    tpl['res'] = res_tpls
    tpl['mon'] = [find(54, d) for d in cfg['monsters'] if find(54, d) is not None]
    ev_idx = find(26)
    pan_idx = find(6)
    if pan_idx is None:
        pan_idx = len(T); T.append(copy.deepcopy(PANDORA_TEMPLATE)); tpl_added.append({'index': pan_idx, 'def': PANDORA_TEMPLATE['def'], 'object_class': 6,
            'reason': 'map has NO class-6 template; verbatim shape of AVA0128.def as carried verbatim by Middle Earth / LOTR same-series maps'})
    assert ev_idx is not None, 'no EVENT template in map'

    # ---- sea candidates: 3x3 all water, 3x3 object-free, inside margins ----
    def sea_ok(x, y, z):
        if x < 2 or y < 2 or x >= W - 2 or y >= W - 2: return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if terr(x + dx, y + dy, z) != 8: return False
                if (x + dx, y + dy, z) in occ: return False
        return True
    cands = [(x, y, z) for z in (0, 1) for y in range(2, W - 2) for x in range(2, W - 2) if sea_ok(x, y, z)]
    rnd.shuffle(cands)
    added = {}

    def take(n, min_gap=4):
        got = []
        for (x, y, z) in cands:
            if (x, y, z) in occ: continue
            if any(z == uz and abs(x - ux) + abs(y - uy) < min_gap for (uz, ux, uy) in got): continue
            # keep 3x3 clear of newly added too
            if any((x + dx, y + dy, z) in occ for dx in (-1, 0, 1) for dy in (-1, 0, 1)): continue
            got.append((z, x, y))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1): occ.add((x + dx, y + dy, z))
            if len(got) == n: break
        return got

    def add_simple(kind, n, gap, idx=None):
        idx = tpl[kind] if idx is None else idx
        picks = take(n, gap)
        for (z, x, y) in picks:
            doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': idx, 'unknown': [0, 0, 0, 0, 0]})
        added[kind] = [[x, y, z] for (z, x, y) in picks]
        return len(picks)

    c = cfg['counts']
    add_simple('flotsam', c['flotsam'], 3)
    add_simple('seachest', c['seachest'], 5)
    add_simple('mermaid', c['mermaid'], 5)
    add_simple('survivor', c['survivor'], 5)
    if tpl['shipwreck']:
        picks = take(c['shipwreck'], 5)
        for k, (z, x, y) in enumerate(picks):
            doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['shipwreck'][k % len(tpl['shipwreck'])], 'unknown': [0, 0, 0, 0, 0]})
        added['shipwreck'] = [[x, y, z] for (z, x, y) in picks]
    if tpl['buoy'] is not None: add_simple('buoy', c['buoy'], 7)
    if tpl['bottle'] is not None and c.get('bottle'):
        picks = take(c['bottle'], 6)
        for (z, x, y) in picks:
            doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['bottle'], 'unknown': [0, 0, 0, 0, 0],
                                   'properties': {'message': 'A sealed bottle drifts here: "Beware the creatures of the deep - and the whirlpools."', 'unknown': [0, 0, 0, 0]}})
        added['bottle'] = [[x, y, z] for (z, x, y) in picks]
    picks = take(c['resource'], 4)
    for k, (z, x, y) in enumerate(picks):
        doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['res'][k % len(tpl['res'])], 'unknown': [0, 0, 0, 0, 0],
                               'properties': {'quantity': 0, 'unknown': [0, 0, 0, 0]}})
    added['resource'] = [[x, y, z] for (z, x, y) in picks]
    picks = take(c['monster'], 8)
    mons = tpl['mon']; mq = [2, 3, 4, 5, 6, 8, 10, 12]
    for k, (z, x, y) in enumerate(picks):
        doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': mons[k % len(mons)], 'unknown': [0, 0, 0, 0, 0],
                               'properties': {'absod_id': 0, 'quantity': mq[k % len(mq)], 'disposition': 4, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}})
    added['monster'] = [[x, y, z] for (z, x, y) in picks]

    # ---- land candidates for Pandora boxes + EVENT objects ----
    def land_ok(x, y, z, need_road):
        if x < 3 or y < 3 or x >= W - 3 or y >= W - 3: return False
        if terr(x, y, z) >= 8: return False
        if tiles[z * W * W + y * W + x]['road_type'] != 0: return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if terr(x + dx, y + dy, z) >= 8: return False
                if (x + dx, y + dy, z) in occ: return False
        if need_road:
            near = False
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                if tiles[z * W * W + (y + dy) * W + (x + dx)]['road_type'] != 0: near = True; break
            if not near: return False
        return True
    land = [(x, y, z) for z in (0, 1) for y in range(3, W - 3) for x in range(3, W - 3) if land_ok(x, y, z, True)]
    if len(land) < cfg['pandora'] + cfg['events'] + 5:
        land += [(x, y, z) for z in (0, 1) for y in range(3, W - 3) for x in range(3, W - 3) if land_ok(x, y, z, False)]
    rnd.shuffle(land)
    landpicks = []
    for (x, y, z) in land:
        if any(z == uz and abs(x - ux) + abs(y - uy) < 6 for (uz, ux, uy) in landpicks): continue
        landpicks.append((z, x, y))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if 0 <= x + dx < W and 0 <= y + dy < W: occ.add((x + dx, y + dy, z))
        if len(landpicks) == cfg['pandora'] + cfg['events']: break
    assert len(landpicks) == cfg['pandora'] + cfg['events'], (cfg['key'], len(landpicks))
    n_pan = cfg['pandora']; n_ev = cfg['events']
    panpicks, evpicks = landpicks[:n_pan], landpicks[n_pan:n_pan + n_ev]

    pan_added = []
    for k, (z, x, y) in enumerate(panpicks):
        guard, msg, exp, gold, arts, creature = PAN_SPECS[k % len(PAN_SPECS)]
        p = event_base()
        p['guardians'] = {'message': msg, 'creatures': stack(guard), 'unknown': [0, 0, 0, 0]}
        p['experience'] = exp
        p['resources']['gold'] = gold
        p['artifacts'] = list(arts)
        p['creatures'] = [{'type': creature[0], 'quantity': creature[1]}]
        doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': pan_idx, 'unknown': [0, 0, 0, 0, 0], 'properties': p})
        pan_added.append({'coord': [x, y, z], 'exp': exp, 'gold': gold, 'guard': guard, 'artifact': list(arts), 'creature': list(creature), 'message': msg})
    ev_added = []
    for k, (z, x, y) in enumerate(evpicks):
        name, msg, res, exp, sks, spells, cre = EVENT_SPECS[k % len(EVENT_SPECS)]
        p = event_base()
        p['guardians'] = {'message': msg, 'unknown': [0, 0, 0, 0]}
        p['experience'] = exp
        for kk, v in res.items(): p['resources'][kk] = v
        p['secondary_skills'] = sks
        p['spells'] = spells
        p['creatures'] = [{'type': t, 'quantity': q} for t, q in cre]
        p['affected_players'] = {cc: True for cc in ALL8}
        p['applies_to_computer'] = 0
        p['cancel_after_first_visit'] = 1
        p['unknown2'] = [0, 0, 0, 0]
        doc['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': ev_idx, 'unknown': [0, 0, 0, 0, 0], 'properties': p})
        ev_added.append({'coord': [x, y, z], 'name': name, 'exp': exp, 'resources': res, 'skills': sks, 'spells': spells, 'creatures': cre, 'message': msg})
    added['pandora'] = [e['coord'] for e in pan_added]
    added['event'] = [e['coord'] for e in ev_added]

    assert json.dumps(doc['objects'][:n_old], sort_keys=True, ensure_ascii=True) == old_objs_sig
    assert json.dumps(doc['objects_templates'][:n_tpl_old], sort_keys=True, ensure_ascii=True) == old_tpls_sig
    assert json.dumps(doc['tiles'], sort_keys=True, ensure_ascii=True) == old_tiles_sig

    # ---- splice additions into original JSON text ----
    new_tpls = doc['objects_templates'][n_tpl_old:]
    new_objs = doc['objects'][n_old:]
    def frag(items): return ''.join(',\n    ' + json.dumps(it, ensure_ascii=True) for it in items)
    m1 = '\n  ],\n  "objects": ['
    m2 = '\n  ],\n  "timed_events": ['
    assert m1 in raw_text and m2 in raw_text, 'splice markers missing'
    ta_end = raw_text.index(m1)
    ob_end = raw_text.index(m2)
    if new_tpls:
        s2 = raw_text[:ta_end] + frag(new_tpls) + raw_text[ta_end:ob_end] + frag(new_objs) + raw_text[ob_end:]
    else:
        s2 = raw_text[:ob_end] + frag(new_objs) + raw_text[ob_end:]
    outj = os.path.join(WORK, cfg['key'] + '.out.json')
    open(outj, 'w', encoding='utf-8', errors='surrogateescape').write(s2)
    out = os.path.join(HERE, cfg['out'])
    rc_w = h3mtxt(outj, out)
    rbj = os.path.join(WORK, cfg['key'] + '.readback.json')
    rc_r = h3mtxt(out, rbj)
    rt = os.path.join(WORK, cfg['key'] + '.rt.h3m')
    rc_rt = h3mtxt(rbj, rt)
    rb = load(rbj)
    rbT = rb['objects_templates']
    cls = Counter(rbT[o['template_idx']].get('object_class') for o in rb['objects'])
    old_same = json.dumps(rb['objects'][:n_old], sort_keys=True, ensure_ascii=True) == old_objs_sig
    tpl_same = json.dumps(rbT[:n_tpl_old], sort_keys=True, ensure_ascii=True) == old_tpls_sig
    tiles_same = json.dumps(rb['tiles'], sort_keys=True, ensure_ascii=True) == old_tiles_sig
    rt_payload_ok = payload(out) == payload(rt)
    rt_md5_equal = md5(out) == md5(rt)
    # main_town ±1 hits among added
    hits = []
    for o in rb['objects'][n_old:]:
        co = o['coordinates']
        for col, m in main_towns.items():
            if abs(co['x'] - m['x']) <= 1 and abs(co['y'] - m['y']) <= 1 and co['z'] == m['z']:
                hits.append({'player': col, 'coord': [co['x'], co['y'], co['z']], 'main_town': m})
    # added object coords collide with old objects?
    oldcoords = set()
    for o in rb['objects'][:n_old]:
        c = o['coordinates']; oldcoords.add((c['x'], c['y'], c['z']))
    coll = [list(c) for c in added.get('pandora', []) + added.get('event', []) + [] ]
    allnew = [(o['coordinates']['x'], o['coordinates']['y'], o['coordinates']['z']) for o in rb['objects'][n_old:]]
    coll_old = [list(c) for c in allnew if c in oldcoords]
    after = water_stats(rb)
    rep = {
        'file': cfg['out'], 'md5': md5(out), 'bytes': os.path.getsize(out),
        'src': src, 'src_md5': md5(src), 'h3mtxt_md5': md5(H3), 'h3mtxt_rc': {'write': rc_w, 'read': rc_r, 'roundtrip': rc_rt},
        'roundtrip_md5': md5(rt), 'roundtrip_payload_identical': rt_payload_ok, 'roundtrip_md5_equal': rt_md5_equal,
        'objects_before': n_old, 'objects_after': len(rb['objects']), 'templates_before': n_tpl_old, 'templates_after': len(rbT),
        'templates_appended': tpl_added,
        'sea_classes_count_after': {str(k): v for k, v in sorted(cls.items()) if k in SEA_CLASSES or k == 54},
        'before': before, 'after': after,
        'added_counts': {k: len(v) for k, v in added.items()},
        'added_total': len(new_objs),
        'coords_sample': {k: v[:3] for k, v in added.items()},
        'added_seed': cfg['seed'],
        'pandora': pan_added, 'events': ev_added,
        'checks': {'old_objects_prefix_unchanged': old_same, 'old_templates_prefix_unchanged': tpl_same,
                   'tiles_unchanged': tiles_same, 'main_town_hits': hits, 'collisions_with_old_coords': coll_old},
        'main_towns': main_towns, 'players_human': [c for c, v in rb['players'].items() if isinstance(v, dict) and v.get('can_be_human')],
    }
    ok = (old_same and tpl_same and tiles_same and rt_payload_ok and not hits and not coll_old
          and len(rb['objects']) - n_old == len(new_objs) and rc_w == 0 and rc_r == 0 and rc_rt == 0)
    rep['checks']['ok'] = ok
    json.dump(rep, open(out + '.report.json', 'w'), ensure_ascii=True, indent=1)
    print(cfg['key'], cfg['out'], 'md5', rep['md5'], 'rt_md5_equal', rt_md5_equal, 'payload_ok', rt_payload_ok,
          'before', before['sea_feature_objects'], before['monsters_on_water'], 'after', after['sea_feature_objects'], after['monsters_on_water'],
          'added', rep['added_counts'], 'ok', ok, flush=True)
    return rep

def main():
    os.makedirs(WORK, exist_ok=True)
    assert md5(H3) == '4a77b5dc58bd9d33d338c6deff85716e', 'h3mtxt md5 mismatch'
    reps = [build(c) for c in MAPS]
    json.dump({'h3mtxt_md5': md5(H3), 'builds': reps}, open(os.path.join(HERE, 'build-report.json'), 'w'), ensure_ascii=True, indent=1)
    print('DONE')

if __name__ == '__main__':
    main()
