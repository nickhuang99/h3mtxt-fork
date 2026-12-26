import json, os, subprocess, importlib.util, tempfile, collections, glob, sys, time
H3='/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
BACKUP='/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
spec=importlib.util.spec_from_file_location('em','/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM=importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)
h=json.load(open('/home/nick/workspace/h3m-i18n/agentA-workspace/headers-10707.json'))
used=set()
for d in glob.glob('/home/nick/diabloforum/maps/2026-12-*')+['/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps']:
    try:
        for n in os.listdir(d): used.add(n.lower())
    except Exception: pass
ok=[x for x in h if 'err' not in x]
pool=[x for x in ok if x['desc_len']<=60 and x['size']>=50000 and x['file'].lower() not in used]
print('pool', len(pool), flush=True)
out=[]; t0=time.time()
for i,x in enumerate(pool):
    p=os.path.join(BACKUP,x['file'])
    if not os.path.exists(p):
        out.append({**x,'err':'missing'}); continue
    w=tempfile.mkdtemp(prefix='pl-'); jf=os.path.join(w,'j.json')
    r=subprocess.run([H3,p,jf],capture_output=True)
    if r.returncode!=0:
        out.append({**x,'err':'h3mtxt rc=%d'%r.returncode}); continue
    doc=json.loads(EM.strip_comments(open(jf,encoding='utf-8',errors='surrogateescape').read()))
    W=doc['basic_info']['map_size']; tiles=doc['tiles']; Z=len(tiles)//(W*W)
    water=sum(1 for t in tiles if t['terrain_type']==8)
    T=doc['objects_templates']
    cls=collections.Counter(T[o['template_idx']]['object_class'] for o in doc['objects'])
    hum=[c for c,v in (doc.get('players') or {}).items() if isinstance(v,dict) and v.get('can_be_human')]
    comp=[c for c,v in (doc.get('players') or {}).items() if isinstance(v,dict) and v.get('can_be_computer')]
    out.append({**x,'W':W,'Z':Z,'difficulty':doc['basic_info'].get('difficulty'),'mhl':doc['basic_info'].get('max_hero_level'),
      'water_tiles':water,'water_pct':round(100*water/len(tiles),1),'objs':len(doc['objects']),'templates':len(T),
      'hum':len(hum),'comp':len(comp),'hum_colors':hum,
      'HERO':cls.get(34,0),'MON':cls.get(54,0),'ART':cls.get(5,0),'PAND':cls.get(6,0),'CHEST':cls.get(101,0),
      'SEACH':cls.get(82,0),'RES':cls.get(79,0),'SHIPWRECK':cls.get(85,0),'FLOT':cls.get(29,0),'EVENT':cls.get(26,0)})
    if i%20==0: print(i, x['file'], f'{time.time()-t0:.0f}s', flush=True)
def san(o):
    if isinstance(o,str): return o.encode('utf-8','surrogateescape').decode('latin-1')
    if isinstance(o,dict): return {k:san(v) for k,v in o.items()}
    if isinstance(o,list): return [san(v) for v in o]
    return o
json.dump(san(out), open('/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/pool-scan.json','w'), ensure_ascii=False, indent=1)
print('done', len(out), f'{time.time()-t0:.0f}s')
