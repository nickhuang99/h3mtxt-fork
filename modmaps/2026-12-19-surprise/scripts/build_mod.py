#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""意外之喜 (happy surprises) feature transplant for 3 classic XL maps.

Adapted from agentA feature-transplant/build_trans.py (2026-12-19). Only ADDS new
objects/timed_events/rumors; every old object is carried over byte-identically.
"""
import copy, hashlib, importlib.util, json, os, subprocess

H3MTXT = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
WORK = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(WORK)
OUTDIR = os.path.join(ART, 'modmaps')
SRC = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
spec = importlib.util.spec_from_file_location('edit_map', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)
W = 144

def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()
def h3mtxt(a, b):
    r = subprocess.run([H3MTXT, a, b], capture_output=True)
    if r.returncode != 0: raise SystemExit('h3mtxt failed %s -> %s: %s' % (a, b, r.stderr[:400]))
def load(p): return json.loads(EM.strip_comments(open(p, 'r', encoding='utf-8', errors='surrogateescape').read()))
def payload(p):
    b = open(p, 'rb').read(2)
    return open(p, 'rb').read()[0:] if b != b'\x1f\x8b' else __import__('gzip').open(p, 'rb').read()

EVENT_TEMPLATE = {"def": "AVZevnt0.def", "passability": [255, 255, 255, 255, 255, 127],
                  "actionability": [0, 0, 0, 0, 0, 128], "allowed_landscapes": [255, 1],
                  "landscape_group": [255, 1], "object_class": 26, "object_subclass": 0,
                  "object_group": 0, "is_ground": 0, "unknown": [0] * 16}
SIGN_TEMPLATE = {"def": "AVXsndg0.def", "passability": [255, 255, 255, 255, 255, 127],
                 "actionability": [0, 0, 0, 0, 0, 128], "allowed_landscapes": [255, 1],
                 "landscape_group": [69, 0], "object_class": 91, "object_subclass": 0,
                 "object_group": 0, "is_ground": 0, "unknown": [0] * 16}
PANDORA_TEMPLATE = {"def": "AVA0128.def", "passability": [255, 255, 255, 255, 255, 127],
                    "actionability": [0, 0, 0, 0, 0, 128], "allowed_landscapes": [255, 1],
                    "landscape_group": [1, 0], "object_class": 6, "object_subclass": 0,
                    "object_group": 4, "is_ground": 0, "unknown": [0] * 16}
ALL8 = ('red', 'blue', 'tan', 'green', 'orange', 'purple', 'teal', 'pink')
HUMANS = ('red', 'blue', 'tan')   # the human playable colours of the 3 maps (Battles of Arcana: red/blue/tan only)

def base_props():
    return {"guardians": {
                "message": "The guardians fall; the old vault opens. Take what the lords left behind.",
                "creatures": [{"type": 41, "quantity": 5}, {"type": 27, "quantity": 6}, {"type": 41, "quantity": 5},
                              {"type": -1, "quantity": 0}, {"type": -1, "quantity": 0}, {"type": -1, "quantity": 0}, {"type": -1, "quantity": 0}],
                "unknown": [0, 0, 0, 0]},
            "experience": 8000, "spell_points": 0, "morale": 0, "luck": 0,
            "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": 4000},
            "primary_skills": {"attack": 0, "defense": 0, "spell_power": 0, "knowledge": 0},
            "secondary_skills": [], "artifacts": [36], "spells": [], "creatures": [],
            "unknown": [0] * 8}

# 6 guarded Pandora boxes: exp 6000-12000, gold 3000-6000, 1 stack of strong creatures, optional artifact
PAN_BOXES = [
    ([(41, 5), (27, 6), (41, 5)], "The guardians fall; the old vault opens. Take what the lords left behind.", 8000, 4000, [36]),
    ([(9, 5), (37, 5), (51, 5)], "A sealed cache. The wardens will not let you pass without a fight.", 10000, 5000, [98]),
    ([(25, 5), (25, 3)], "Scouts' cache - guarded by what remains of the border patrol.", 6000, 3000, []),
    ([(79, 5), (65, 5)], "The box hums with power. Break its seal and claim the reward.", 12000, 6000, [123]),
    ([(93, 5), (103, 5)], "A vault of the deep. The keepers are old, but they still bite.", 10000, 5000, []),
    ([(37, 4), (51, 4)], "The last gift of the renegade mage - guarded, as everything here is.", 8000, 4000, [36]),
]
PAN_CREATURES = [(112, 12), (41, 8), (114, 10), (79, 6), (95, 8), (37, 8)]  # 1 stack each (strong)

EVENTS = [
    ("Roadside offer", {"gold": 1500}, 0, [], [], []),
    ("Old battlefield", {"ore": 5, "wood": 5, "gold": 500}, 0, [], [], []),
    ("Mercenaries' bargain", {}, 0, [], [], [(112, 6)]),
    ("Scroll of the watchtower", {}, 0, [], [41], []),
    ("Tactician's lesson", {}, 0, [{"type": 7, "level": 2}], [], []),
    ("Hidden shrine", {}, 4000, [], [], []),
    ("Grail's echo", {"gold": 2000}, 2000, [], [], []),
    ("Pilgrim's blessing", {}, 0, [], [], [(27, 4)]),
]
SIGN_MAP_SPECIFIC = "A hidden route crosses {name}. Scout it before you commit."
SIGNS = [
    "Guarded boxes on the roads hide experience, gold and relics. Break the guards to claim them.",
    "Veteran seers give quests; their rewards are worth the detour.",
    "Battles of Arcana: the road forks toward the arcane towers. Scout before you commit.",
    "The underground can be reached through the gates. Do not go alone.",
    "Beware the fortresses held by the AI teams. Scouting first saves armies.",
    "Every road leads somewhere: some to treasure, some to a fight. Pick wisely.",
]
RUMORS = [
    ("The old war", "After the Last War, the vaults were sealed and their wardens left to rot on the highways."),
    ("Stipends of the alliance", "The old alliance still pays gold every week to those who hold its colours."),
    ("The guarded boxes", "Beware the guarded boxes - the greedy open them at their own peril."),
]

def clearances(doc):
    """Euclidean distance (floor z=0) to nearest occupied tile. Objects + main_town +-1 are blocked."""
    occ = [[[False] * W for _ in range(W)] for _ in range(2)]
    for o in doc['objects']:
        c = o['coordinates']; x, y, z = c['x'], c['y'], c['z']
        if 0 <= x < W and 0 <= y < W and 0 <= z < 2: occ[z][y][x] = True
    for v in doc['players'].values():
        mt = v.get('main_town')
        if mt and mt.get('coordinates'):
            c = mt['coordinates']; x, y, z = c['x'], c['y'], c['z']
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if 0 <= x + dx < W and 0 <= y + dy < W and 0 <= z < 2: occ[z][y + dy][x + dx] = True
    return occ

def score_tiles(doc, occ, want_road=True):
    """Candidate clearing score: land, free 3x3 (immediate neighbourhood), distance to nearest obstacle."""
    tiles = doc['tiles']
    # distance transform (chebyshev) on land, flood from obstacles
    from collections import deque
    dist = [[[-1] * W for _ in range(W)] for _ in range(2)]
    dq = deque()
    for z in (0, 1):
        for y in range(W):
            for x in range(W):
                if occ[z][y][x]: dist[z][y][x] = 0; dq.append((z, y, x))
    while dq:
        z, y, x = dq.popleft(); d = dist[z][y][x]
        if d >= 6: continue
        for dy, dx in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < W and 0 <= xx < W and dist[z][yy][xx] == -1:
                dist[z][yy][xx] = d + 1; dq.append((z, yy, xx))
    def road_near(x, y, z):
        for dy in (-1, 0, 0, 1, -1, 1, -1, 1):
            for dx in (-1, -1, 1, 0, 0, -1, 1, 1):
                xx, yy = x + dx, y + dy
                if 0 <= xx < W and 0 <= yy < W and tiles[z * W * W + yy * W + xx]['road_type'] != 0: return True
        return False
    out = []
    for z in (0, 1):
        for y in range(3, W - 3):
            for x in range(3, W - 3):
                t = tiles[z * W * W + y * W + x]
                if t['terrain_type'] >= 8: continue          # water / rock
                if t['road_type'] != 0: continue             # never block a road
                # chebyshev distance to nearest occupied cell >= 3 (3x3 free)
                if dist[z][y][x] != -1 and dist[z][y][x] < 3: continue
                if any(occ[z][y + dy][x + dx] for dx in (-1, 0, 1) for dy in (-1, 0, 1)): continue
                rn = road_near(x, y, z)
                if want_road and not rn: continue
                out.append((z, x, y, rn))
    return out

def pick_tiles(cands, want, min_gap=6):
    picked = []
    for z, x, y, rn in cands:
        if any(uz == z and abs(ux - x) + abs(uy - y) < min_gap for (uz, ux, uy) in picked): continue
        picked.append((z, x, y))
        if len(picked) == want: break
    return picked

def transplant(doc, tag):
    T = doc['objects_templates']
    mt_all = {c: v['main_town']['coordinates'] for c, v in doc['players'].items()
              if v.get('can_be_human') and v.get('main_town') and v['main_town'].get('coordinates')}
    occ = clearances(doc)
    cands = score_tiles(doc, occ, want_road=True)
    if len(cands) < 20: cands = score_tiles(doc, occ, want_road=False)
    # order candidates: prefer near-road & z=0, spread out; deterministic
    cands.sort(key=lambda c: (c[0], 0 if c[3] else 1, c[2], c[1]))
    picks = pick_tiles(cands, 6 + 8 + 6, min_gap=6)
    assert len(picks) == 20, (tag, len(picks))
    n_pan, n_ev, n_sg = picks[:6], picks[6:14], picks[14:20]

    added = {'pandora': [], 'event': [], 'sign': []}
    # templates: reuse map's existing class templates if present, else append verbatim templates
    def tmpl_for(cls, default):
        for i, t in enumerate(T):
            if t.get('object_class') == cls: return i
        T.append(copy.deepcopy(default)); return len(T) - 1
    pan_idx = tmpl_for(6, PANDORA_TEMPLATE)
    ev_idx = tmpl_for(26, EVENT_TEMPLATE)
    sg_idx = tmpl_for(91, SIGN_TEMPLATE)

    for k, ((z, x, y), (guard, msg, exp, gold, arts)) in enumerate(zip(n_pan, PAN_BOXES)):
        props = base_props()
        props['guardians']['message'] = msg
        creds = [{"type": t, "quantity": q} for t, q in guard] + [{"type": -1, "quantity": 0}] * (7 - len(guard))
        props['guardians']['creatures'] = creds
        props['experience'] = exp
        props['resources']['gold'] = gold
        props['artifacts'] = list(arts)
        props['creatures'] = [{"type": PAN_CREATURES[k][0], "quantity": PAN_CREATURES[k][1]}]
        o = {'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': pan_idx,
             'unknown': [0, 0, 0, 0, 0], 'properties': props}
        doc['objects'].append(o)
        added['pandora'].append({'coord': [x, y, z], 'exp': exp, 'gold': gold, 'guard': guard, 'artifact': list(arts), 'creature': list(PAN_CREATURES[k])})

    for (z, x, y), (name, res, exp, sks, spells, cre) in zip(n_ev, EVENTS):
        props = base_props()
        props['guardians'] = {**base_props()['guardians']}
        props['guardians']['creatures'] = [{"type": -1, "quantity": 0}] * 7
        props['resources'] = {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": 0}
        for k, v in res.items(): props['resources'][k] = v
        props['experience'] = exp
        props['artifacts'] = []
        props['secondary_skills'] = sks
        props['spells'] = spells
        props['creatures'] = [{"type": t, "quantity": q} for t, q in cre]
        props['affected_players'] = {c: (c in ALL8) for c in ALL8}
        props['applies_to_computer'] = 0
        props['cancel_after_first_visit'] = 1
        props['unknown2'] = [0, 0, 0, 0]
        o = {'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': ev_idx,
             'unknown': [0, 0, 0, 0, 0], 'properties': props}
        doc['objects'].append(o)
        added['event'].append({'coord': [x, y, z], 'name': name, 'gold': res.get('gold', 0), 'exp': exp,
                               'res': res, 'skills': sks, 'spells': spells, 'creatures': cre})

    # signs: rotate wording per map using first char of tag to vary the "Battles" line only
    for i, ((z, x, y), msg) in enumerate(zip(n_sg, SIGNS)):
        if 'Battles of Arcana' in msg: msg = msg.replace('Battles of Arcana', tag.split('-surprise')[0].replace('-', ' '))
        o = {'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': sg_idx,
             'unknown': [0, 0, 0, 0, 0], 'properties': {'message': msg, 'unknown': [0, 0, 0, 0]}}
        doc['objects'].append(o)
        added['sign'].append({'coord': [x, y, z], 'msg': msg})

    te = doc.setdefault('timed_events', [])
    def timed(name, msg, gold, day, repeat, human=True, computer=False):
        te.append({"name": name, "message": msg,
                   "resources": {"wood": 0, "mercury": 0, "ore": 0, "sulfur": 0, "crystal": 0, "gems": 0, "gold": gold},
                   "affected_players": {c: (c in HUMANS and human) for c in ALL8},
                   "applies_to_human": 1 if human else 0, "applies_to_computer": 1 if computer else 0,
                   "day_of_first_occurence": day, "repeat_after_days": repeat, "unknown": [0] * 16})
    n0 = len(te)
    timed("Alliance stipend I", "The old alliance pays its weekly gold to the human banners.", 500, 6, 7)
    timed("Alliance stipend II", "The old alliance doubles its weekly stipend.", 500, 13, 7)
    timed("War chest", "A war chest is opened for the human banners' campaign.", 2000, 27, 0)
    added['timed_events'] = [{'name': e['name'], 'gold': e['resources']['gold'], 'day': e['day_of_first_occurence'],
                              'repeat': e['repeat_after_days']} for e in te[n0:]]

    rm = doc['additional_info'].setdefault('rumors', [])
    for name, text in RUMORS: rm.append({'name': name, 'text': text})
    added['rumors'] = len(RUMORS)

    # verify: no new object within main_town +-1 of any human player
    for c in doc['objects'][-20:]:
        co = c['coordinates']
        for col, mt in mt_all.items():
            if co['z'] == mt['z'] and abs(co['x'] - mt['x']) <= 1 and abs(co['y'] - mt['y']) <= 1:
                raise SystemExit('COLLISION with main_town %s at %s' % (col, co))
    return added, picks

def main():
    os.makedirs(OUTDIR, exist_ok=True)
    bases = [
        ('Avalon - The Holy Grail.h3m', 'Avalon-The-Holy-Grail-surprise.h3m', 'Avalon - The Holy Grail (Surprise edition)'),
        ('Battles of Arcana.h3m', 'Battles-of-Arcana-surprise.h3m', 'Battles of Arcana (Surprise edition)'),
        ('The Lost Treasure.h3m', 'The-Lost-Treasure-surprise.h3m', 'The Lost Treasure (Surprise edition)'),
    ]
    rep = {'method': 'happy-surprises transplant (build_mod.py, adapted from feature-transplant/build_trans.py)',
           'h3mtxt_md5': md5(H3MTXT), 'builds': []}
    for src, out_name, title in bases:
        srch = os.path.join(SRC, src)
        srcj = os.path.join(WORK, 'srcjson', os.path.splitext(src)[0].replace(' ', '_').replace('-', '-') + '.json')
        if not os.path.exists(srcj):
            srcj = os.path.join(WORK, 'srcjson', src.replace(' ', '_').replace('.h3m', '.json'))
        h3mtxt(srch, srcj)
        doc = copy.deepcopy(load(srcj))
        n_old = len(doc['objects']); old_prefix = copy.deepcopy(doc['objects'])
        added, picks = transplant(doc, out_name)
        doc['basic_info']['name'] = title
        desc = doc['basic_info'].get('description', '')
        doc['basic_info']['description'] = (desc + ' | SURPRISE EDITION: +6 guarded Pandora boxes (6000-12000 exp, 3000-6000 gold, 1 strong stack, optional artifact), +8 reward EVENT objects, +6 SIGN hints, +3 human timed gold events, +3 rumors. Old map untouched.')
        outj = os.path.join(WORK, out_name + '.out.json')
        open(outj, 'wb').write(json.dumps(doc, ensure_ascii=False).encode('utf-8', 'surrogateescape'))
        out = os.path.join(OUTDIR, out_name)
        h3mtxt(outj, out)
        rbj = os.path.join(WORK, out_name + '.readback.json')
        h3mtxt(out, rbj)
        rb = load(rbj)
        T = rb['objects_templates']
        from collections import Counter
        cls = Counter(T[o['template_idx']].get('object_class') for o in rb['objects'])
        # old objects prefix identical?
        old_same = json.dumps(rb['objects'][:n_old], sort_keys=True, ensure_ascii=True) == json.dumps(old_prefix, sort_keys=True, ensure_ascii=True)
        # roundtrip
        rth = os.path.join(WORK, out_name + '.rt.h3m')
        h3mtxt(rbj, rth)
        rtj = os.path.join(WORK, out_name + '.rt.json')
        h3mtxt(rth, rtj)
        rt_ok = payload(out) == payload(rth)
        mt = {c: v['main_town']['coordinates'] for c, v in rb['players'].items()
              if v.get('can_be_human') and v.get('main_town') and v['main_town'].get('coordinates')}
        collides = []
        for o in rb['objects'][n_old:]:
            co = o['coordinates']
            for col, m in mt.items():
                if co['z'] == m['z'] and abs(co['x'] - m['x']) <= 1 and abs(co['y'] - m['y']) <= 1:
                    collides.append((col, co))
        # count
        n_pan = cls.get(6, 0); n_ev = cls.get(26, 0); n_sg = cls.get(91, 0)
        # baseline counts from the source map's own JSON
        src_doc = load(srcj)
        sT = src_doc['objects_templates']
        scls = Counter(sT[o['template_idx']].get('object_class') for o in src_doc['objects'])
        base_counts = {'pandora_class6': scls.get(6, 0), 'event_class26': scls.get(26, 0), 'sign_class91': scls.get(91, 0),
                       'timed_events': len(src_doc.get('timed_events') or []),
                       'rumors': len(src_doc['additional_info'].get('rumors') or [])}
        delta = {'pandora': n_pan - base_counts['pandora_class6'], 'event': n_ev - base_counts['event_class26'],
                 'sign': n_sg - base_counts['sign_class91'],
                 'timed_events': len(rb.get('timed_events') or []) - base_counts['timed_events'],
                 'rumors': len(rb['additional_info'].get('rumors') or []) - base_counts['rumors']}
        ok = (delta == {'pandora': 6, 'event': 8, 'sign': 6, 'timed_events': 3, 'rumors': 3}
              and old_same and rt_ok and not collides and len(rb['objects']) - n_old == 20)
        rec = {'file': out_name, 'out_path': out, 'md5': md5(out), 'bytes': os.path.getsize(out), 'title': title,
               'base': src, 'base_md5': md5(srch), 'h3mtxt_md5': md5(H3MTXT),
               'counts': {'objects': len(rb['objects']), 'old_objects': n_old, 'pandora_class6': n_pan,
                          'event_class26': n_ev, 'sign_class91': n_sg,
                          'timed_events': len(rb.get('timed_events') or []),
                          'rumors': len(rb['additional_info'].get('rumors') or [])},
               'added_counts': {'pandora': len(added['pandora']), 'event': len(added['event']), 'sign': len(added['sign']),
                                'timed_events': len(added['timed_events']), 'rumors': added['rumors']},
               'checks': {'ok': ok, 'roundtrip_md5_identical': rt_ok, 'old_objects_prefix_unchanged': old_same,
                          'main_town_collisions': collides},
               'base_counts': base_counts, 'delta': delta,
               'added': added, 'players_human': sorted(mt.keys()), 'main_towns': mt}
        print(json.dumps({k: rec[k] for k in ('file', 'md5', 'bytes', 'counts', 'checks')}, ensure_ascii=True), flush=True)
        rep['builds'].append(rec)
    json.dump(rep, open(os.path.join(WORK, 'build-report-surprise.json'), 'w'), ensure_ascii=True, indent=1)
    json.dump(rep, open(os.path.join(ART, 'build-report-surprise.json'), 'w'), ensure_ascii=True, indent=1)
    print('DONE')

if __name__ == '__main__':
    main()
