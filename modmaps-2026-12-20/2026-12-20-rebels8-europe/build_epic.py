#!/usr/bin/env python3
"""Sea-feature + restrained good-events transplant for REBELS8.H3M and Europe v1.3.h3m.
Appends ONLY (old objects untouched, spliced into the ORIGINAL h3mtxt JSON text so every
old byte including surrogate-escaped strings survives). All templates used are the map's OWN
(for class 6 Pandora on Europe, which has a class-6 template but no 'guardians' key, the
spliced object carries the known object-level guardians property; REBELS8 has both keys).
"""
import copy, gzip, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)

def load(p): return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))
def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()
def payload(p):
    b = open(p, 'rb').read(2)
    return gzip.open(p, 'rb').read() if b == b'\x1f\x8b' else open(p, 'rb').read()
def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0: raise SystemExit('h3mtxt fail %s -> %s: %s' % (a, b, r.stderr[:300]))

SEA_CLASSES = (29, 82, 52, 85, 86, 11, 111, 59, 79, 101, 54)


def stack(pairs):
    out = [{"type": t, "quantity": q} for t, q in pairs]
    out += [{"type": -1, "quantity": 0}] * (7 - len(out))
    return out

# 5-8 guarded Pandora boxes (class 6) + 3-6 good EVENTs (class 26)
PANDORAS = [
    ([(41, 2), (27, 3)], "A sealed box lies before you. Its guardians will not give it up freely.", 1500, 500, [], [(112, 6)]),
    ([(25, 3), (21, 2)], "An old vault, half-buried. The wardens still keep their watch.", 2000, 600, [36], [(41, 3)]),
    ([(51, 2), (37, 2)], "The pact-stone hums. Defeat its keepers and claim the reward.", 2500, 800, [], [(79, 2)]),
    ([(9, 2), (37, 2)], "A border patrol left this cache behind, guarded to the last.", 1500, 400, [], [(95, 3)]),
    ([(79, 2), (65, 2)], "Scouts whisper of a guarded box near the coast road.", 2000, 700, [98], [(114, 3)]),
    ([(93, 2), (103, 2)], "A renegade mage's parting gift, sealed by a small garrison.", 2500, 800, [], [(37, 4)]),
]
EVENTS = [
    ("Pilgrims' Oath", "A band of pilgrims camps nearby and shares their cause with you.",
     1000, {"attack": 1}, [(14, 4)], [(14, 3)]),
    ("Old Siege Stores", "An abandoned siege camp still holds crates and a few eager recruits.",
     1500, {"defense": 1}, [(18, 3)], [(18, 2)]),
    ("War College Lesson", "A retired tactician drills your captains before moving on.",
     2000, {"knowledge": 1}, [(12, 2)], [(12, 2)]),
    ("Mages' Circle Gift", "Wandering mages reward worthy travellers with knowledge and troops.",
     2500, {"spell_power": 1}, [(16, 2)], [(16, 2)]),
]


def empty_event_props():
    return {"experience": 0, "spell_points": 0, "morale": 0, "luck": 0,
            "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": 0},
            "primary_skills": {"attack": 0, "defense": 0, "spell_power": 0, "knowledge": 0},
            "secondary_skills": [], "artifacts": [], "spells": [], "creatures": [], "unknown": [0] * 8,
            "affected_players": {c: True for c in ('red', 'blue', 'tan', 'green', 'orange', 'purple', 'teal', 'pink')},
            "applies_to_computer": 0, "cancel_after_first_visit": 1, "unknown2": [0, 0, 0, 0]}


def pan_props(guard, msg, exp, gold, arts, creatures, has_guardians_key):
    p = {"experience": exp, "spell_points": 0, "morale": 0, "luck": 0,
         "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": gold},
         "primary_skills": {"attack": 0, "defense": 0, "spell_power": 0, "knowledge": 0},
         "secondary_skills": [], "artifacts": list(arts), "spells": [],
         "creatures": [{"type": t, "quantity": q} for t, q in creatures],
         "unknown": [0] * 8}
    if has_guardians_key:
        p = {"guardians": {"message": msg, "creatures": stack(guard), "unknown": [0, 0, 0, 0]}, **p}
    return p


def build(src_json_name, tag, out_h3m, seed, n_pan=6, n_ev=4, sea_extra=150):
    rnd = random.Random(seed)
    w = tempfile.mkdtemp(prefix='epicbuild-')
    srcj = os.path.join(HERE, 'work', src_json_name)
    j = load(srcj)
    W = j['basic_info']['map_size']; T = j['objects_templates']; tiles = j['tiles']
    n_old = len(j['objects']); n_tpl_zero = len(T)
    old_sig = json.dumps(j['objects'][:n_old], sort_keys=True)
    old_tpl_sig = json.dumps(T, sort_keys=True)
    hist_eq = json.dumps({k: j[k] for k in ('basic_info', 'players', 'additional_info', 'tiles', 'timed_events', 'padding') if k in j}, sort_keys=True)

    def terr(x, y, z): return tiles[z * W * W + y * W + x]['terrain_type']
    occ = set()
    for o in j['objects']:
        c = o['coordinates']; occ.add((c['x'], c['y'], c['z']))
    mt_block = set()
    for col, v in j['players'].items():
        mt = v.get('main_town') if isinstance(v, dict) else None
        if mt and mt.get('coordinates'):
            c = mt['coordinates']
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for zz in (0, 1):
                        mt_block.add((c['x'] + dx, c['y'] + dy, zz))
    blocked = set(occ) | set(mt_block)

    def find(cls, defhint=None):
        for i, t in enumerate(T):
            if t.get('object_class') == cls and (defhint is None or t.get('def') == defhint):
                return i
        return None

    def water_tpl(cls):
        return [i for i, t in enumerate(T) if t.get('object_class') == cls and t.get('object_subclass') in (110, 111, 112, 113, 114, 115, 116, 117)]

    tpl = {'flotsam': find(29), 'seachest': find(82), 'mermaid': find(52), 'wreck': [i for i in (find(85, 'AVAwrek0.def'), find(85, 'AVAwre20.def')) if i is not None],
           'survivor': find(86), 'buoy': find(11), 'whirlpool': find(111), 'bottle': find(59),
           'res': [i for i in (find(79, 'AVTwood0.def'), find(79, 'AVTore0.def'), find(79, 'AVTmerc0.def'), find(79, 'AVTsulf0.def'), find(79, 'AVTgems0.def'), find(79, 'AVTcrys0.def')) if i is not None],
           'chest': find(101)}
    mon_tpl = water_tpl(54)
    # keep only templates that the map itself actually placed on water, if any, else all water-subclass 54
    water_used = set(o['template_idx'] for o in j['objects'] if T[o['template_idx']]['object_class'] == 54 and terr(o['coordinates']['x'], o['coordinates']['y'], o['coordinates']['z']) == 8)
    mon_tpl = [i for i in mon_tpl if i in water_used] + [i for i in mon_tpl if i not in water_used]
    print(tag, 'templates:', {k: (v if not isinstance(v, list) else v) for k, v in tpl.items()}, 'mon_tpl', [(i, T[i]['def']) for i in mon_tpl])

    def ok_water(x, y, z):
        if x < 3 or y < 3 or x >= W - 3 or y >= W - 3: return False
        if terr(x, y, z) != 8: return False
        if (x, y, z) in blocked: return False
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if (x + dx, y + dy, z) in blocked: return False
        return True

    cands = [(x, y, z) for z in (0, 1) for y in range(3, W - 3) for x in range(3, W - 3) if ok_water(x, y, z)]
    rnd.shuffle(cands)
    print(tag, 'open-water candidates', len(cands))

    def take(n, min_gap=2):
        got = []
        for (x, y, z) in cands:
            if (x, y, z) in blocked: continue
            if any(z == uz and abs(x - ux) + abs(y - uy) < min_gap for (uz, ux, uy) in got): continue
            if any((x + dx, y + dy, z) in blocked for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))): continue
            got.append((z, x, y)); blocked.add((x, y, z))
            if len(got) == n: break
        return got

    added = {}
    def add_simple(kind, n, gap):
        idx = tpl[kind]
        picks = take(n, gap)
        for (z, x, y) in picks:
            j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': idx, 'unknown': [0, 0, 0, 0, 0]})
        added[kind] = [[x, y, z] for (z, x, y) in picks]

    # target: sea-feature narrow count -> ~12-14/1000 water tiles from ~3.4/1000
    wt = sum(1 for t in tiles if t['terrain_type'] == 8)
    base_sea = sum(1 for o in j['objects'][:n_old] if T[o['template_idx']]['object_class'] in SEA_CLASSES and terr(o['coordinates']['x'], o['coordinates']['y'], o['coordinates']['z']) == 8)
    target_per1000 = 12.0
    need = max(0, int(round(target_per1000 * wt / 1000.0)) - base_sea)
    print(tag, 'water', wt, 'base_sea', base_sea, 'need for %.0f/1000 ->' % target_per1000, need)
    # distribute: flotsam ~50%, seachest ~14%, others rest
    n_flot = int(need * 0.50); n_seach = int(need * 0.13)
    rest = need - n_flot - n_seach
    kinds = [('mermaid', 0.14), ('wreck', 0.16), ('survivor', 0.10), ('buoy', 0.08), ('whirlpool', 0.04), ('bottle', 0.10), ('res', 0.20), ('chest', 0.06), ('monster', 0.12)]
    tot_w = sum(w_ for _, w_ in kinds)
    counts = {k: max(1, int(round(rest * w_ / tot_w))) for k, w_ in kinds}
    counts['whirlpool'] = max(2, int(need * 0.02)); counts['monster'] = max(6, int(need * 0.05)); counts['bottle'] = max(3, int(need * 0.04))

    add_simple('flotsam', n_flot, 2)
    add_simple('seachest', n_seach, 3)
    add_simple('mermaid', counts['mermaid'], 4)
    picks = take(counts['wreck'], 4)
    for k, (z, x, y) in enumerate(picks):
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['wreck'][k % len(tpl['wreck'])], 'unknown': [0, 0, 0, 0, 0]})
    added['wreck'] = [[x, y, z] for (z, x, y) in picks]
    add_simple('survivor', counts['survivor'], 4)
    add_simple('buoy', counts['buoy'], 5)
    add_simple('whirlpool', counts['whirlpool'], 8)
    if tpl['bottle'] is not None:
        picks = take(counts['bottle'], 5)
        for (z, x, y) in picks:
            j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['bottle'], 'unknown': [0, 0, 0, 0, 0],
                                 'properties': {'message': 'A sealed bottle drifts here. The note warns of currents, sea monsters and whirlpools.', 'unknown': [0, 0, 0, 0]}})
        added['bottle'] = [[x, y, z] for (z, x, y) in picks]
    else:
        added['bottle'] = []
    picks = take(counts['res'], 3)
    for k, (z, x, y) in enumerate(picks):
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['res'][k % len(tpl['res'])], 'unknown': [0, 0, 0, 0, 0],
                             'properties': {'quantity': 0, 'unknown': [0, 0, 0, 0]}})
    added['resource'] = [[x, y, z] for (z, x, y) in picks]
    add_simple('chest', counts['chest'], 4)
    # sea monsters: small gradient quantity 2-25, disposition 4 (hostile)
    qs = [2, 3, 5, 8, 12, 16, 20, 25]
    picks = take(counts['monster'], 5)
    for k, (z, x, y) in enumerate(picks):
        idx = mon_tpl[k % len(mon_tpl)]; q = qs[k % len(qs)]
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': idx, 'unknown': [0, 0, 0, 0, 0],
                             'properties': {'absod_id': 0, 'quantity': q, 'disposition': 4, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}})
    added['monster'] = [[x, y, z] for (z, x, y) in picks]
    added['monster_tpl'] = [[T[mon_tpl[k % len(mon_tpl)]]['def'], qs[k % len(qs)]] for k in range(len(picks))]

    # ---- land good events: Pandora (class 6) + EVENT (class 26) ----
    pan_idx = find(6); ev_idx = find(26)
    assert pan_idx is not None and ev_idx is not None, (pan_idx, ev_idx)
    # detect whether existing class-6 template objects carry 'guardians' (REBELS8 yes, Europe no)
    has_guardians_key = any('guardians' in (o.get('properties') or {}) for o in j['objects'][:n_old] if T[o['template_idx']]['object_class'] == 6)

    def clear3(z, x, y):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (x + dx, y + dy, z) in blocked: return False
        return True

    def near_road(z, x, y):
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            if tiles[z * W * W + (y + dy) * W + (x + dx)]['road_type'] != 0: return True
        return False

    land = []
    for z in (0, 1):
        for y in range(3, W - 3):
            for x in range(3, W - 3):
                if terr(x, y, z) in (8, 9): continue
                if tiles[z * W * W + y * W + x]['road_type'] != 0: continue
                if not near_road(z, x, y): continue
                if not clear3(z, x, y): continue
                land.append((z, x, y))
    if len(land) < n_pan + n_ev * 2:
        land = [(z, x, y) for z in (0, 1) for y in range(3, W - 3) for x in range(3, W - 3)
                if terr(x, y, z) not in (8, 9) and tiles[z * W * W + y * W + x]['road_type'] == 0 and clear3(z, x, y)]
    rnd.shuffle(land)
    picks = []
    for (z, x, y) in land:
        if any(z == uz and abs(x - ux) + abs(y - uy) < 7 for (uz, ux, uy) in picks): continue
        picks.append((z, x, y))
        if len(picks) == n_pan + n_ev: break
    assert len(picks) == n_pan + n_ev, (len(picks), n_pan + n_ev)
    pan_picks, ev_picks = picks[:n_pan], picks[n_pan:]

    pan_added = []
    for k, ((z, x, y), (guard, msg, exp, gold, arts, cre)) in enumerate(zip(pan_picks, PANDORAS[:n_pan])):
        p = pan_props(guard, msg, exp, gold, arts, cre, has_guardians_key)
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': pan_idx, 'unknown': [0, 0, 0, 0, 0], 'properties': p})
        pan_added.append({'coord': [x, y, z], 'exp': exp, 'gold': gold, 'guard': guard, 'artifact': arts, 'creatures': cre})

    ev_added = []
    for (z, x, y), (name, msg, exp, prim, cre, guard) in zip(ev_picks, EVENTS[:n_ev]):
        p = empty_event_props()
        p['guardians'] = {'message': msg, 'creatures': stack(guard), 'unknown': [0, 0, 0, 0]}
        p['experience'] = exp
        for kk, vv in prim.items(): p['primary_skills'][kk] = vv
        p['creatures'] = [{'type': t, 'quantity': q} for t, q in cre]
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': ev_idx, 'unknown': [0, 0, 0, 0, 0], 'properties': p})
        ev_added.append({'coord': [x, y, z], 'name': name, 'exp': exp, 'primary': prim, 'creatures': cre, 'guard': guard})

    assert json.dumps(j['objects'][:n_old], sort_keys=True) == old_sig, 'old objects changed!'
    assert json.dumps(T, sort_keys=True) == old_tpl_sig, 'templates changed!'
    assert len(T) == n_tpl_zero, 'added templates (not allowed: use map own templates)'

    # splice into original JSON text
    raw = open(srcj, encoding='utf-8', errors='surrogateescape').read()
    new_objs = j['objects'][n_old:]
    ob_end = raw.index('\n  ],\n  "timed_events": [')
    def frag(items):
        return ''.join(',\n    ' + json.dumps(it, ensure_ascii=True) for it in items)
    s2 = raw[:ob_end] + frag(new_objs) + raw[ob_end:]
    out_json = os.path.join(w, 'out.json')
    open(out_json, 'w', encoding='utf-8', errors='surrogateescape').write(s2)
    out_path = out_h3m if os.path.isabs(out_h3m) else os.path.join(HERE, out_h3m)
    h3mtxt(out_json, out_path)
    # readback + roundtrip
    backj = os.path.join(w, 'back.json'); rt = os.path.join(w, 'rt.h3m'); rtj = os.path.join(w, 'rt.json')
    h3mtxt(out_path, backj); h3mtxt(backj, rt); h3mtxt(rt, rtj)
    rb_rc = subprocess.run([H3, out_path, os.path.join(w, 'x.json')], capture_output=True).returncode
    rt_ok = payload(out_path) == payload(rt)
    rb = load(backj)
    rT = rb['objects_templates']
    old_ok = json.dumps(rb['objects'][:n_old], sort_keys=True) == old_sig
    rest_eq = all(json.dumps(rb[k], sort_keys=True) == json.dumps(j[k], sort_keys=True) for k in ('basic_info', 'players', 'additional_info', 'tiles', 'timed_events'))
    def sea_count(doc, TT):
        tt = doc['tiles']; W_ = doc['basic_info']['map_size']; c = 0
        for o in doc['objects']:
            cc = o['coordinates']
            if tt[cc['z'] * W_ * W_ + cc['y'] * W_ + cc['x']]['terrain_type'] == 8 and TT[o['template_idx']]['object_class'] in SEA_CLASSES:
                c += 1
        return c
    before_sea = sea_count({'objects': rb['objects'][:n_old], 'tiles': rb['tiles'], 'basic_info': rb['basic_info']}, rT)
    after_sea = sea_count(rb, rT)
    # main_town check: source has no players.*.main_town (all 8 missing) -> report explicitly
    mts = {c: (v.get('main_town') or {}).get('coordinates') if isinstance(v, dict) else None for c, v in rb['players'].items()}
    mt_hits = []
    for o in rb['objects'][n_old:]:
        co = o['coordinates']
        for col, mt in mts.items():
            if mt and co['z'] == mt['z'] and abs(co['x'] - mt['x']) <= 1 and abs(co['y'] - mt['y']) <= 1:
                mt_hits.append((col, co))
    # collisions with existing object coordinates / blocked tiles
    coll = [o['coordinates'] for o in rb['objects'][n_old:] if (o['coordinates']['x'], o['coordinates']['y'], o['coordinates']['z']) in occ or (o['coordinates']['x'], o['coordinates']['y'], o['coordinates']['z']) in mt_block]
    allc = {}
    for o in rb['objects']:
        c = rT[o['template_idx']]['object_class']; allc[c] = allc.get(c, 0) + 1
    rep = {
        'src': src_json_name, 'out': os.path.basename(out_path), 'title': tag, 'seed': seed,
        'h3mtxt_md5': md5(H3), 'out_md5': md5(out_path), 'bytes': os.path.getsize(out_path),
        'readback_rc': rb_rc, 'roundtrip_md5_identical': rt_ok,
        'objects_before': n_old, 'objects_after': len(rb['objects']), 'new_objects': len(rb['objects']) - n_old,
        'templates_before': len(T), 'templates_after': len(rT),
        'water_tiles': wt,
        'sea_feature_before': before_sea, 'sea_feature_after': after_sea,
        'sea_per1000_before': round(before_sea * 1000.0 / wt, 2), 'sea_per1000_after': round(after_sea * 1000.0 / wt, 2),
        'added_counts': {k: (len(v) if isinstance(v, list) and k != 'monster_tpl' else None) for k, v in added.items() if k != 'monster_tpl'},
        'sea_added_total': sum(len(v) for k, v in added.items() if k not in ('monster_tpl',)),
        'coords_sample': {k: (v[:5] if isinstance(v, list) else v) for k, v in added.items() if k != 'monster_tpl'},
        'sea_added_full': {k: v for k, v in added.items()},
        'pandora_added': pan_added, 'event_added': ev_added,
        'class6_before': None, 'class26_before': None,
        'class6_after': allc.get(6, 0), 'class26_after': allc.get(26, 0),
        'class6_added': n_pan, 'class26_added': n_ev,
        'pandora_has_object_guardians_key': has_guardians_key,
        'main_town_source': mts, 'main_town_hits_in_added': mt_hits,
        'collisions_with_existing_coords': coll,
        'old_objects_prefix_exact': old_ok, 'rest_sections_eq': rest_eq,
    }
    # baseline class counts from source (pre-splice)
    sc = {}
    for o in j['objects'][:n_old]:
        c = T[o['template_idx']]['object_class']; sc[c] = sc.get(c, 0) + 1
    rep['class6_before'] = sc.get(6, 0); rep['class26_before'] = sc.get(26, 0)
    json.dump(rep, open(out_path + '.report.json', 'w'), indent=1)
    print(tag, 'md5', rep['out_md5'], 'objs', n_old, '->', rep['objects_after'], 'sea', before_sea, '->', after_sea,
          '=%.1f/1000' % rep['sea_per1000_after'], 'rt', rt_ok, 'old', old_ok, 'rest', rest_eq, 'coll', len(coll), 'mt_hits', len(mt_hits))


if __name__ == '__main__':
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ART, 'out')
    os.makedirs(outdir, exist_ok=True)
    build('rebels.json', 'REBELS8', os.path.join(outdir, 'REBELS8-sea-ev.h3m'), 20261220, n_pan=6, n_ev=4)
    build('europe.json', 'Europe_v1.3', os.path.join(outdir, 'Europe_v1.3-sea-ev.h3m'), 20261221, n_pan=5, n_ev=3)
