#!/usr/bin/env python3
"""Sea-feature transplant onto COPIES of 3 XL maps (self-templates only, append-only).
Copied from agentA-workspace/2026-12-20-modmaps/build_sea.py (original untouched);
changes: per-map SRC, only templates existing in the map, 3x3 open-water rule,
main_town +-1 exclusion, monster gap >=6 / ordinary gap >=3 (Chebyshev), small monster stacks.
"""
import copy, hashlib, importlib.util, json, os, random, subprocess, sys, tempfile

H3 = '/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
BACKUP = '/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
HERE = os.path.dirname(os.path.abspath(__file__))
SEA_CLASSES = [11, 29, 52, 59, 79, 82, 85, 86, 101, 111]

spec = importlib.util.spec_from_file_location('em', '/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM = importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)

def load(p):
    return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

def h3mtxt(a, b):
    r = subprocess.run([H3, a, b], capture_output=True)
    if r.returncode != 0:
        raise SystemExit('h3mtxt fail: %s' % r.stderr[:300])
    return r.returncode

SEACREAT = ['AVWelmw0.def', 'AVWelma0.def', 'AVWelme0.def', 'AVWelmf0.def', 'AVWelfw0.def', 'AVWelfx0.def', 'AVWicee.def', 'AVWstorm.def']

def build(src_name, out_name, seed, conf):
    src = os.path.join(BACKUP, src_name)
    rnd = random.Random(seed)
    w = tempfile.mkdtemp(prefix='seabuild-')
    srcj = os.path.join(w, 'src.json')
    h3mtxt(src, srcj)
    j = load(srcj)
    W = j['basic_info']['map_size']; T = j['objects_templates']; tiles = j['tiles']
    Z = j['basic_info'].get('has_two_levels') and 2 or 1
    Z = len(tiles) // (W * W)

    def terr(x, y, z):
        return tiles[z * W * W + y * W + x]['terrain_type']

    def inb(x, y, z):
        return 0 <= x < W and 0 <= y < W and 0 <= z < Z

    # --- before stats
    def cls_of(o):
        return T[o['template_idx']].get('object_class')
    water_count = sum(1 for t in tiles if t['terrain_type'] == 8)
    before_by_cls = {}
    for o in j['objects']:
        c = o['coordinates']
        if inb(c['x'], c['y'], c['z']) and terr(c['x'], c['y'], c['z']) == 8:
            cl = cls_of(o)
            if cl in SEA_CLASSES or cl == 54:
                k = str(cl)
                before_by_cls[k] = before_by_cls.get(k, 0) + 1

    occ_all = set()      # every object coordinate (including oob, so we never add near them)
    for o in j['objects']:
        c = o['coordinates']; occ_all.add((c['x'], c['y'], c['z']))
    mt_hits = []
    for col, v in j['players'].items():
        if isinstance(v, dict) and v.get('main_town') and v['main_town'].get('coordinates'):
            c = v['main_town']['coordinates']
            mt_hits.append((col, c['x'], c['y'], c['z']))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    xx, yy = c['x'] + dx, c['y'] + dy
                    if inb(xx, yy, c['z']): occ_all.add((xx, yy, c['z']))
    mt_set = {(x, y, z) for (_, x, y, z) in mt_hits}

    # --- templates (EXISTING ONLY)
    def find(cls, defn=None):
        for i, t in enumerate(T):
            if t.get('object_class') == cls and (defn is None or t.get('def') == defn):
                return i
        return None
    tpl = {
        'flotsam': find(29), 'seachest': find(82), 'mermaid': find(52),
        'shipwreck': find(85), 'survivor': find(86), 'whirlpool': find(111),
        'bottle': find(59), 'buoy': find(11), 'chest': find(101),
    }
    res = {}
    for r, d in [('wood', 'AVTwood0.def'), ('ore', 'AVTore0.def'), ('gems', 'AVTgems0.def'), ('crystal', 'AVTcrys0.def'), ('sulfur', 'AVTsulf0.def')]:
        i = find(79, d)
        if i is not None: res[r] = i
    if not res:
        i = find(79)
        if i is not None: res['any'] = i
    mon = {}
    for d in SEACREAT:
        i = find(54, d)
        if i is not None: mon[d] = i

    # --- open-water 3x3 check
    def open_water_3x3(x, y, z):
        if x < 2 or y < 2 or x >= W - 2 or y >= W - 2: return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                xx, yy = x + dx, y + dy
                if terr(xx, yy, z) != 8: return False
                if (xx, yy, z) in occ_all: return False
        return True

    cands = [(x, y, z) for z in range(Z) for y in range(2, W - 2) for x in range(2, W - 2)
             if terr(x, y, z) == 8 and (x, y, z) not in occ_all]
    rnd.shuffle(cands)
    placed = []   # (kind, x, y, z, template_idx, props)

    def cheb(a, b): return max(abs(a[0] - b[0]), abs(a[1] - b[1]))
    def free_spot(x, y, z, gap_ord=3, gap_mon=6, is_mon=False):
        if not open_water_3x3(x, y, z): return False
        # gap against already-placed THIS RUN objects
        for (_, px, py, pz, *_) in placed:
            if pz != z: continue
            g = gap_mon if is_mon else gap_ord
            if cheb((x, y), (px, py)) < g: return False
        # monsters keep >=6 away from any existing class-54 object on the map
        if is_mon:
            for o in j['objects']:
                if cls_of(o) == 54:
                    c = o['coordinates']
                    if c['z'] == z and cheb((x, y), (c['x'], c['y'])) < gap_mon: return False
        # ordinary objects keep >= gap_ord from existing objects (occ_all has exact coords)
        for (ox, oy, oz) in occ_all:
            if oz == z and cheb((x, y), (ox, oy)) < gap_ord: return False
        return True

    def take(n, gap_ord=3, gap_mon=6, is_mon=False):
        got = []
        for (x, y, z) in cands:
            if (x, y, z) in occ_all: continue
            if not free_spot(x, y, z, gap_ord, gap_mon, is_mon): continue
            got.append((x, y, z)); occ_all.add((x, y, z))
            if len(got) == n: break
        return got

    def add_simple(kind, n, gap=3, gap_mon=6, is_mon=False):
        if tpl.get(kind) is None: return 0
        picks = take(n, gap, gap_mon, is_mon)
        for (x, y, z) in picks:
            placed.append((kind, x, y, z, tpl[kind], None))
        return len(picks)

    added = {}
    for kind, n, gap in conf.get('simple', []):
        added[kind] = add_simple(kind, n, gap)

    if tpl.get('bottle') is not None and conf.get('bottle'):
        picks = take(conf['bottle'], 4)
        for (x, y, z) in picks:
            placed.append(('bottle', x, y, z, tpl['bottle'],
                           {'message': 'A bottle sealed with wax drifts on the swell. The note inside speaks of reefs, currents and the old sea-monsters.', 'unknown': [0, 0, 0, 0]}))
        added['bottle'] = len(picks)
        added['bottle_coords'] = [(x, y, z) for (x, y, z) in picks]
    elif conf.get('bottle'):
        added['bottle'] = 0

    if res and conf.get('floating_resource'):
        picks = take(conf['floating_resource'], 4)
        rnames = list(res)
        for k, (x, y, z) in enumerate(picks):
            placed.append(('floating_resource', x, y, z, res[rnames[k % len(rnames)]],
                           {'quantity': 0, 'unknown': [0, 0, 0, 0]}))
        added['floating_resource'] = len(picks)
        added['floating_resource_coords'] = [(x, y, z) for (x, y, z) in picks]

    # sea monsters: class 54, small gradient stacks (tier 2-4, quantity 2..6)
    if mon and conf.get('sea_monster'):
        picks = take(conf['sea_monster'], 3, 6, True)
        mnames = list(mon)
        mspec = []
        for k, (x, y, z) in enumerate(picks):
            d = mnames[k % len(mnames)]
            q = conf.get('mon_qty', [2, 3, 4, 5, 6])[k % len(conf.get('mon_qty', [2, 3, 4, 5, 6]))]
            disp = 4
            placed.append(('sea_monster', x, y, z, mon[d],
                           {'absod_id': 0, 'quantity': q, 'disposition': disp, 'never_flees': 0, 'does_not_grow': 0, 'unknown': [0, 0]}))
            mspec.append({'def': d, 'quantity': q, 'disposition': disp, 'coords': [x, y, z]})
        added['sea_monster'] = len(picks)
        added['sea_monster_spec'] = mspec

    # --- append ONLY new objects (never modify existing)
    n_before = len(j['objects'])
    for (kind, x, y, z, tidx, props) in placed:
        o = {'coordinates': {'x': x, 'y': y, 'z': z}, 'template_idx': tidx, 'unknown': [0, 0, 0, 0, 0]}
        if props is not None: o['properties'] = props
        j['objects'].append(o)
    n_after = len(j['objects'])

    out_json = os.path.join(w, 'out.json')
    open(out_json, 'w', encoding='utf-8', errors='surrogateescape').write(json.dumps(j, ensure_ascii=False))
    out_h3m = os.path.join(HERE, out_name)
    rc_out = h3mtxt(out_json, out_h3m)

    # --- verify: read back the produced h3m, count, roundtrip md5
    rb_json = os.path.join(w, 'rb.json')
    rc_rb = h3mtxt(out_h3m, rb_json)
    rb = load(rb_json)
    rt_h3m = os.path.join(w, 'rt.h3m')
    rc_rt = h3mtxt(rb_json, rt_h3m)
    md5_out = hashlib.md5(open(out_h3m, 'rb').read()).hexdigest()
    md5_rt = hashlib.md5(open(rt_h3m, 'rb').read()).hexdigest()
    after_by_cls = {}
    for o in rb['objects']:
        c = o['coordinates']
        if inb(c['x'], c['y'], c['z']) and terr(c['x'], c['y'], c['z']) == 8:
            cl = cls_of(o)
            if cl in SEA_CLASSES or cl == 54:
                after_by_cls[str(cl)] = after_by_cls.get(str(cl), 0) + 1
    # main_town hit check on ALL added coordinates
    mt_hit_added = []
    for (kind, x, y, z, tidx, props) in placed:
        for (col, mx, my, mz) in mt_hits:
            if z == mz and abs(x - mx) <= 1 and abs(y - my) <= 1:
                mt_hit_added.append((kind, x, y, z, col, mx, my, mz))
    # verify original objects intact: compare first n_before objects to source json
    srcj2 = load(srcj)
    orig_ok = (rb['objects'][:n_before] == srcj2['objects'])
    rep = {
        'file': out_name, 'src': src, 'src_md5': hashlib.md5(open(src, 'rb').read()).hexdigest(),
        'seed': seed,
        'h3mtxt_rc': {'to_json': rc_out, 'readback': rc_rb, 'roundtrip': rc_rt},
        'md5': md5_out, 'md5_roundtrip': md5_rt, 'roundtrip_match': md5_out == md5_rt,
        'bytes': os.path.getsize(out_h3m),
        'map_size': W, 'levels': Z, 'water_tiles': water_count,
        'objects_before': n_before, 'objects_after': n_after, 'objects_readback': len(rb['objects']),
        'orig_objects_intact': orig_ok,
        'templates_used': {k: v for k, v in tpl.items() if v is not None} | {'res': res, 'monster': mon},
        'added': added,
        'new_coords': {k: [(p[1], p[2], p[3]) for p in placed if p[0] == k] for k in sorted({p[0] for p in placed})},
        'main_towns': mt_hits, 'main_town_hits_in_added': mt_hit_added,
        'before_sea_counts_on_water': before_by_cls, 'after_sea_counts_on_water': after_by_cls,
        'before_density_per_1000': round(sum(before_by_cls.values()) * 1000.0 / water_count, 2),
        'after_density_per_1000': round(sum(after_by_cls.values()) * 1000.0 / water_count, 2),
    }
    json.dump(rep, open(os.path.join(HERE, out_name + '.report.json'), 'w'), indent=1)
    print(out_name, 'md5', md5_out, 'rt_match', md5_out == md5_rt, 'rc', rc_out, rc_rb, rc_rt,
          'objs', n_before, '->', n_after, 'orig_intact', orig_ok,
          'density', rep['before_density_per_1000'], '->', rep['after_density_per_1000'],
          'added', {k: v for k, v in added.items() if isinstance(v, int)},
          'mt_hits', len(mt_hit_added), flush=True)
    return rep

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'all':
        build('La Guerre des Nations_1186.h3m', 'La_Guerre_des_Nations_1186_sea.h3m', 20261219,
              {'simple': [('flotsam', 120, 3), ('seachest', 30, 4), ('mermaid', 14, 5), ('survivor', 14, 5),
                          ('shipwreck', 14, 5), ('whirlpool', 3, 10), ('buoy', 6, 8), ('chest', 12, 5)],
               'bottle': 6, 'floating_resource': 24, 'sea_monster': 24, 'mon_qty': [2, 3, 4, 5, 6, 4, 3, 5]})
        build('飞来的希望 (2).h3m', 'Feilaide_Xiwang_2_sea.h3m', 20261220,
              {'simple': [('flotsam', 40, 3), ('seachest', 15, 4), ('mermaid', 8, 5), ('survivor', 8, 5),
                          ('shipwreck', 8, 5), ('whirlpool', 2, 10), ('buoy', 4, 8), ('chest', 4, 5)],
               'bottle': 4, 'floating_resource': 0, 'sea_monster': 20, 'mon_qty': [2, 3, 4, 5, 6, 4, 3, 5]})
        build('Avalon - The Holy Grail.h3m', 'Avalon_The_Holy_Grail_sea.h3m', 20261221,
              {'simple': [('flotsam', 30, 3), ('seachest', 12, 4), ('mermaid', 8, 5), ('survivor', 8, 5),
                          ('shipwreck', 8, 5), ('whirlpool', 2, 10), ('chest', 6, 5)],
               'bottle': 0, 'floating_resource': 12, 'sea_monster': 20, 'mon_qty': [2, 3, 4, 5, 6, 4, 3, 5]})
    else:
        raise SystemExit('usage: build_sea_multi.py all')
