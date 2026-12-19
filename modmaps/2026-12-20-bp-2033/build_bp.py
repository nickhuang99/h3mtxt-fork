#!/usr/bin/env python3
"""Sea-feature + good-EVENT transplant for the two Battle for Power 8-player XL maps.
Appends ONLY (old objects untouched). Uses the map's own templates for sea objects;
EVENT template taken from the 2026-12-19 feature-transplant recipe (AVZevnt0.def)."""
import copy, gzip, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)

EVENT_TEMPLATE = {"def": "AVZevnt0.def", "passability": [255, 255, 255, 255, 255, 127],
                  "actionability": [0, 0, 0, 0, 0, 128], "allowed_landscapes": [255, 1],
                  "landscape_group": [255, 1], "object_class": 26, "object_subclass": 0,
                  "object_group": 0, "is_ground": 0, "unknown": [0] * 16}

def load(p):
    return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0:
        raise SystemExit('h3mtxt fail %s -> %s: %s' % (a, b, r.stderr[:300]))

def payload(p):
    b = open(p, 'rb').read(2)
    return gzip.open(p, 'rb').read() if b == b'\x1f\x8b' else open(p, 'rb').read()

def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()

def empty_event_props():
    return {"guardians": None, "experience": 0, "spell_points": 0, "morale": 0, "luck": 0,
            "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": 0},
            "primary_skills": {"attack": 0, "defense": 0, "spell_power": 0, "knowledge": 0},
            "secondary_skills": [], "artifacts": [], "spells": [], "creatures": [],
            "unknown": [0] * 8,
            "affected_players": {c: True for c in ('red', 'blue', 'tan', 'green', 'orange', 'purple', 'teal', 'pink')},
            "applies_to_computer": 0, "cancel_after_first_visit": 1, "unknown2": [0, 0, 0, 0]}

def stack(pairs):
    out = [{"type": t, "quantity": q} for t, q in pairs]
    out += [{"type": -1, "quantity": 0}] * (7 - len(out))
    return out

# 4 restrained good events (experience / creatures / attributes), each with a small gradient guard.
EVENTS = [
    {"name": "Pilgrims' Oath", "msg": "A band of pilgrims camps by the road and shares your cause.",
     "exp": 1000, "primary": {"attack": 1}, "creatures": [(14, 6)], "guard": [(14, 8)]},
    {"name": "Old Siege Stores", "msg": "An abandoned siege camp still holds crates and a few eager recruits.",
     "exp": 1500, "primary": {"defense": 1}, "creatures": [(18, 5)], "guard": [(18, 6)]},
    {"name": "War College Lesson", "msg": "A retired tactician drills your captains before moving on.",
     "exp": 2000, "primary": {"knowledge": 1}, "creatures": [(12, 4)], "guard": [(12, 5)]},
    {"name": "Mages' Circle Gift", "msg": "Wandering mages reward worthy travelers with knowledge and troops.",
     "exp": 2500, "primary": {"spell_power": 1}, "creatures": [(16, 4)], "guard": [(16, 5)]},
]

COUNTS = dict(flotsam=120, mermaid=30, wreck=25, whirlpool=4, buoy=15, bottle=15,
              resource=60, chest=20, monster=25)

def build(src_h3m, out_name, seed, EV_coords=None):
    rnd = random.Random(seed)
    w = tempfile.mkdtemp(prefix='bpbuild-')
    srcj = os.path.join(w, 'src.json')
    h3mtxt(src_h3m, srcj)
    j = load(srcj)
    W = j['basic_info']['map_size']; T = j['objects_templates']; tiles = j['tiles']
    n_old = len(j['objects'])
    old_objects_sig = json.dumps(j['objects'][:n_old], sort_keys=True)

    def terr(x, y, z): return tiles[z * W * W + y * W + x]['terrain_type']
    occ = set()
    for o in j['objects']:
        c = o['coordinates']; occ.add((c['x'], c['y'], c['z']))
    for col, v in j['players'].items():
        mt = v.get('main_town') if isinstance(v, dict) else None
        if mt and mt.get('coordinates'):
            c = mt['coordinates']
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for zz in (0, 1):
                        occ.add((c['x'] + dx, c['y'] + dy, zz))

    def find(cls, defhint=None):
        for i, t in enumerate(T):
            if t.get('object_class') == cls and (defhint is None or t.get('def') == defhint):
                return i
        return None

    tpl = {'flotsam': find(29), 'mermaid': find(52), 'wreck0': find(85, 'AVAwrek0.def'),
           'wreck2': find(85, 'AVAwre20.def'), 'whirlpool': find(111), 'buoy': find(11),
           'bottle': find(59), 'chest': find(101),
           'res': [find(79, d) for d in ('AVTwood0.def', 'AVTore0.def', 'AVTmerc0.def', 'AVTsulf0.def', 'AVTgems0.def', 'AVTcrys0.def')],
           'mon': [find(54, d) for d in ('AVWcdrg.def', 'AVWicee.def', 'AVWstorm.def', 'AVWelfx0.def')]}
    assert all(v is not None for v in tpl.values() if not isinstance(v, list)), tpl
    assert all(v is not None for v in tpl['res'] + tpl['mon']), tpl

    # candidate water tiles: keep a 1-tile margin (no adjacency to any object) so channels stay open
    def ok_water(x, y, z):
        if x < 3 or y < 3 or x >= W - 3 or y >= W - 3: return False
        if terr(x, y, z) != 8: return False
        if (x, y, z) in occ: return False
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)):
            if (x + dx, y + dy, z) in occ: return False
        return True

    cands = [(x, y, z) for z in (0, 1) for y in range(3, W - 3) for x in range(3, W - 3) if ok_water(x, y, z)]
    rnd.shuffle(cands)

    def take(n, min_gap=2):
        got = []
        for (x, y, z) in cands:
            if (x, y, z) in occ: continue
            if any(z == uz and abs(x - ux) + abs(y - uy) < min_gap for (uz, ux, uy) in got): continue
            # keep adjacency clean too
            if any((x + dx, y + dy, z) in occ for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))): continue
            got.append((z, x, y)); occ.add((x, y, z))
            if len(got) == n: break
        return got

    added = {}
    def add_simple(kind, n, gap, tpl_idx=None):
        idx = tpl[kind] if tpl_idx is None else tpl_idx
        picks = take(n, gap)
        for (z, x, y) in picks:
            j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': idx, 'unknown': [0, 0, 0, 0, 0]})
        added[kind] = [(x, y, z) for (z, x, y) in picks]

    add_simple('flotsam', COUNTS['flotsam'], 2)
    add_simple('mermaid', COUNTS['mermaid'], 4)
    picks = take(COUNTS['wreck'], 4)
    for k, (z, x, y) in enumerate(picks):
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['wreck0'] if k % 2 else tpl['wreck2'], 'unknown': [0, 0, 0, 0, 0]})
    added['wreck'] = [(x, y, z) for (z, x, y) in picks]
    add_simple('whirlpool', COUNTS['whirlpool'], 8)
    add_simple('buoy', COUNTS['buoy'], 6)

    picks = take(COUNTS['bottle'], 6)
    for (z, x, y) in picks:
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['bottle'], 'unknown': [0, 0, 0, 0, 0],
                             'properties': {'message': 'A sealed bottle drifts here: "Beware the creatures of the deep - and the whirlpools."', 'unknown': [0, 0, 0, 0]}})
    added['bottle'] = [(x, y, z) for (z, x, y) in picks]

    picks = take(COUNTS['resource'], 3)
    for k, (z, x, y) in enumerate(picks):
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tpl['res'][k % len(tpl['res'])], 'unknown': [0, 0, 0, 0, 0],
                             'properties': {'quantity': 0, 'unknown': [0, 0, 0, 0]}})
    added['resource'] = [(x, y, z) for (z, x, y) in picks]

    add_simple('chest', COUNTS['chest'], 4)

    mon_specs = [(tpl['mon'][0], 3), (tpl['mon'][1], 2), (tpl['mon'][2], 4), (tpl['mon'][3], 5)]
    picks = take(COUNTS['monster'], 6)
    for k, (z, x, y) in enumerate(picks):
        idx, q = mon_specs[k % len(mon_specs)]
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': idx, 'unknown': [0, 0, 0, 0, 0],
                             'properties': {'absod_id': 0, 'quantity': q, 'disposition': 4, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}})
    added['monster'] = [(x, y, z) for (z, x, y) in picks]

    # ---- good EVENT objects (class 26 template appended) ----
    ev_idx = len(T); T.append(copy.deepcopy(EVENT_TEMPLATE))
    # candidate land tiles: free, non-water/non-rock, near road, 3x3 clear, not main_town
    def clear3(z, x, y):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (x + dx, y + dy, z) in occ: return False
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
                if not near_road(z, x, y): continue
                if not clear3(z, x, y): continue
                land.append((z, x, y))
    rnd.shuffle(land)
    evpicks = []
    for (z, x, y) in land:
        if any(z == uz and abs(x - ux) + abs(y - uy) < 8 for (uz, ux, uy) in evpicks): continue
        evpicks.append((z, x, y))
        if len(evpicks) == len(EVENTS): break
    assert len(evpicks) == len(EVENTS), len(evpicks)
    ev_added = []
    for (z, x, y), ev in zip(evpicks, EVENTS):
        p = empty_event_props()
        p['guardians'] = {'message': ev['msg'], 'creatures': stack(ev['guard']), 'unknown': [0, 0, 0, 0]}
        p['experience'] = ev['exp']
        for k, v in ev['primary'].items(): p['primary_skills'][k] = v
        p['creatures'] = [{'type': t, 'quantity': q} for t, q in ev['creatures']]
        j['objects'].append({'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': ev_idx, 'unknown': [0, 0, 0, 0, 0], 'properties': p})
        ev_added.append({'coord': [x, y, z], 'name': ev['name'], 'exp': ev['exp'], 'primary': ev['primary'],
                         'creatures': ev['creatures'], 'guard': ev['guard']})
    added['event'] = [(c['coord'][0], c['coord'][1], c['coord'][2]) for c in ev_added]

    assert json.dumps(j['objects'][:n_old], sort_keys=True) == old_objects_sig, 'old objects changed!'

    # SPLICE the additions into the ORIGINAL h3mtxt JSON text so every byte of the
    # original document (including string surrogates and enum comments) survives untouched.
    raw_text = open(srcj, encoding='utf-8', errors='surrogateescape').read()
    new_tpls = j['objects_templates'][len(T) - 1:]
    new_objs = j['objects'][n_old:]
    # templates array ends right before its closing "  ]," followed by "objects": [
    ta_end = raw_text.index('\n  ],\n  "objects": [')
    # objects array ends right before its closing "  ]," followed by "timed_events":
    ob_end = raw_text.index('\n  ],\n  "timed_events":')
    def frag(items):
        return ''.join(',\n    ' + json.dumps(it, ensure_ascii=True) for it in items)
    s2 = raw_text[:ta_end] + frag(new_tpls) + raw_text[ta_end:ob_end] + frag(new_objs) + raw_text[ob_end:]
    out_json = os.path.join(w, 'out.json')
    open(out_json, 'w', encoding='utf-8', errors='surrogateescape').write(s2)
    out_h3m = os.path.join(HERE, out_name)
    h3mtxt(out_json, out_h3m)
    rt = os.path.join(w, 'rt.h3m')
    back = os.path.join(w, 'back.json')
    h3mtxt(out_h3m, back)
    h3mtxt(back, rt)
    rt_ok = payload(out_h3m) == payload(rt)
    rep = {'src': src_h3m, 'src_md5': md5(src_h3m), 'out': out_name, 'out_md5': md5(out_h3m), 'seed': seed,
           'old_objects': n_old, 'new_objects': len(j['objects']) - n_old,
           'added_counts': {k: len(v) for k, v in added.items()},
           'coords_sample': {k: [list(c) for c in v[:3]] for k, v in added.items()},
           'events': ev_added, 'roundtrip_payload_identical': rt_ok}
    json.dump(rep, open(os.path.join(HERE, out_name + '.report.json'), 'w'), indent=1)
    print(out_name, 'md5', rep['out_md5'], 'added', rep['added_counts'], 'rt_ok', rt_ok)

if __name__ == '__main__':
    build(os.path.join(HERE, 'src/bp2v2.h3m'), 'BP-2v2v2v2-sea-ev.h3m', 20261220)
    build(os.path.join(HERE, 'src/bp4v4.h3m'), 'BP-4v4-sea-ev.h3m', 20261221)
