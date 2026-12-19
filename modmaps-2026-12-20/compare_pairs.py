#!/usr/bin/env python3
"""Pairwise diff of h3mtxt-exported JSON for modified-map samples.
Uses the same reader as edit_map.py (comments stripped) and the h3mtxt utf-8/surrogateescape rule."""
import json, os, sys, subprocess, importlib.util, hashlib, gzip
H3='/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt'
spec=importlib.util.spec_from_file_location('em','/home/nick/workspace/h3m-i18n/h3mtxt-fork/tools/edit_map.py')
EM=importlib.util.module_from_spec(spec); spec.loader.exec_module(EM)
D='/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052'
OUT=os.path.dirname(os.path.abspath(__file__))

def load_json(p):
    return json.loads(EM.strip_comments(open(p, encoding='utf-8', errors='surrogateescape').read()))

def h3m_to_json(h3m, js):
    r=subprocess.run([H3,h3m,js],capture_output=True)
    if r.returncode!=0: raise SystemExit('h3mtxt rc=%d %s'%(r.returncode,r.stderr[:200]))
    return load_json(js)

def walk_diff(a,b,path=''):
    """field-level diff: returns list of (path, kind, aval, bval)"""
    out=[]
    if type(a)!=type(b):
        out.append((path,'type',repr(a)[:80],repr(b)[:80])); return out
    if isinstance(a,dict):
        for k in sorted(set(a)|set(b)):
            p=path+'.'+k if path else k
            if k not in a: out.append((p,'added',None,repr(b[k])[:80]))
            elif k not in b: out.append((p,'removed',repr(a[k])[:80],None))
            else: out.extend(walk_diff(a[k],b[k],p))
    elif isinstance(a,list):
        if len(a)!=len(b): out.append((path,'list_len',len(a),len(b)))
        for i in range(min(len(a),len(b))):
            out.extend(walk_diff(a[i],b[i],'%s[%d]'%(path,i)))
    else:
        if a!=b: out.append((path,'changed',repr(a)[:80],repr(b)[:80]))
    return out

if __name__=='__main__':
    fa,fb=sys.argv[1],sys.argv[2]
    tag=os.path.basename(fa).replace('.h3m','')+'__VS__'+os.path.basename(fb).replace('.h3m','')
    w=os.path.join(OUT,'work',tag); os.makedirs(w,exist_ok=True)
    ja=h3m_to_json(os.path.join(D,fa), os.path.join(w,'a.json'))
    jb=h3m_to_json(os.path.join(D,fb), os.path.join(w,'b.json'))
    diffs=walk_diff(ja,jb)
    from collections import Counter
    top=Counter()
    for p,k,_,_ in diffs:
        # top-level section + one level
        seg=p.split('[')[0].split('.')
        top['.'.join(seg[:2]) if len(seg)>2 else '.'.join(seg)] += 1
    print('TOTAL DIFFS',len(diffs))
    for k,v in top.most_common(40): print('  %5d  %s'%(v,k))
    json.dump({'a':fa,'b':fb,'total':len(diffs),'by_section':dict(top),'diffs':diffs}, open(os.path.join(OUT,'pairs','diff-%s.json'%tag),'w'))
