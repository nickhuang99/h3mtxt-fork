#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Isolated load gate for the 9 add-only maps — PRIVATE display :95 + PRIVATE
WINEPREFIX /home/nick/.wine32-h3m-gate95 (never :0 / ~/.wine32 / :97+gate97,
which another worker is using).

Positive control NEW_heroesportal_xied.h3m.ctrl-7e2cb353 must CRASH and be named
before every batch is trusted; each map is then loaded into the SINGLE SCENARIO
list; a crash names the map file and quarantines it.

Usage: gate_addonly95.py [name ...]     (default: all *_addonly.h3m in SRC)
"""
import os, sys, json, time, shutil, hashlib, subprocess

G = '/home/nick/.wine32-h3m-gate95/drive_c/GOG Games/HoMM 3 Complete'
MAPS = G + '/Maps'
CTRL = '/home/nick/workspace/h3m-i18n/ctrl-crash-samples/NEW_heroesportal_xied.h3m.ctrl-7e2cb353'
SRC = '/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly'
HERE = '/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/gate'
SHOTS = HERE + '/shots95'
QUAR = HERE + '/crashed95'
DISP = ':95'
PREFIX = '/home/nick/.wine32-h3m-gate95'
BATCH = 5


def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()

def clear_log():
    p = G + '/HD_CRASH_LOG.txt'
    if os.path.exists(p): os.remove(p)

def clear_maps():
    for f in os.listdir(MAPS):
        try: os.remove(os.path.join(MAPS, f))
        except Exception: pass

def kill_prefix():
    subprocess.run(['wineserver', '-k'], env={**os.environ, 'WINEPREFIX': PREFIX}, capture_output=True)
    time.sleep(2)

def xdo(*args, timeout=10):
    env = {**os.environ, 'DISPLAY': DISP}
    return subprocess.run(['xdotool', *args], env=env, capture_output=True, timeout=timeout)

def run_once(label, timeout_s=120):
    kill_prefix(); clear_log()
    logf = open(os.path.join(SHOTS, 'game-%s.log' % label), 'wb')
    p = subprocess.Popen(['wine', 'Heroes3 HD.exe'], cwd=G,
                         env={**os.environ, 'DISPLAY': DISP, 'WINEPREFIX': PREFIX, 'WINEARCH': 'win32'},
                         stdout=logf, stderr=subprocess.STDOUT)
    try:
        wid = None
        for _ in range(40):
            time.sleep(1)
            r = xdo('search', '--name', 'Heroes of Might and Magic III')
            ids = [x for x in r.stdout.decode().split() if x.strip()]
            if ids:
                wid = ids[-1]; break
            if p.poll() is not None: break
        if wid: xdo('windowactivate', wid)
        time.sleep(18)
        if wid: xdo('windowfocus', wid)
        xdo('mousemove', '838', '165'); time.sleep(0.4); xdo('click', '1'); time.sleep(4)
        xdo('mousemove', '850', '156'); time.sleep(0.6); xdo('click', '1'); time.sleep(15)
        subprocess.run(['import', '-display', DISP, '-window', 'root',
                        os.path.join(SHOTS, 'list-%s.png' % label)], capture_output=True, timeout=20)
        crashed = os.path.exists(G + '/HD_CRASH_LOG.txt')
        mapfile = ''
        if crashed:
            raw = open(G + '/HD_CRASH_LOG.txt', 'rb').read()
            try: txt = raw.decode('gbk', 'replace')
            except Exception: txt = raw.decode('latin-1')
            for line in txt.splitlines():
                if 'Map file' in line:
                    mapfile = line.strip(); break
        alive = p.poll() is None
        return {'label': label, 'crashed': bool(crashed), 'mapfile': mapfile,
                'process_alive': alive, 'rc': p.poll()}
    finally:
        kill_prefix(); logf.close()

def ctrl_ok(r):
    return r['crashed'] and 'xied' in r['mapfile'].lower()

def main():
    os.makedirs(SHOTS, exist_ok=True); os.makedirs(QUAR, exist_ok=True)
    clear_maps()
    want = sys.argv[1:]
    if want:
        names = sorted(want)
    else:
        names = sorted(f for f in os.listdir(SRC) if f.lower().endswith('.h3m') and 'addonly' in f.lower())
    print('total maps', len(names), names, flush=True)
    result = {'ts': time.strftime('%F %T'), 'display': DISP, 'wineprefix': PREFIX,
              'names': names, 'md5': {n: md5(os.path.join(SRC, n)) for n in names},
              'batches': [], 'crashed': [], 'all_pass': False}
    # positive control (before any map)
    shutil.copy2(CTRL, MAPS + '/NEW_heroesportal_xied.h3m')
    r = run_once('ctrl0')
    result['ctrl0'] = r
    print('CTRL0', json.dumps(r), flush=True)
    clear_maps()
    if not ctrl_ok(r):
        result['ctrl_failed'] = True
        json.dump(result, open(HERE + '/gate-result.json', 'w'), ensure_ascii=False, indent=1)
        print('CTRL_FAILED'); return
    for bi, i in enumerate(range(0, len(names), BATCH), 1):
        chunk = names[i:i + BATCH]
        # per-batch positive control (only the control in Maps, then cleared)
        clear_maps()
        shutil.copy2(CTRL, MAPS + '/NEW_heroesportal_xied.h3m')
        rc = run_once('b%d-ctrl' % bi)
        clear_maps()
        okc = ctrl_ok(rc)
        rec = {'batch': bi, 'n': len(chunk), 'maps': chunk, 'ctrl_ok': okc, 'ctrl': rc, 'rounds': []}
        print('B%d CTRL ok=%s %s' % (bi, okc, json.dumps(rc)), flush=True)
        if not okc:
            rec['ctrl_failed'] = True
            result['batches'].append(rec); break
        for n in chunk: shutil.copy2(os.path.join(SRC, n), os.path.join(MAPS, n))
        pend = list(chunk); rnd = 0
        while pend:
            rnd += 1
            if rnd > 80:
                rec['rounds'].append({'why': 'too many rounds'}); break
            r = run_once('b%d-r%d' % (bi, rnd))
            mf = (r.get('mapfile') or '').strip()
            rec['rounds'].append(r)
            print('B%d r%d %s mf=%r pending=%d' % (bi, rnd, 'CRASH' if r['crashed'] else 'NO_CRASH', mf, len(pend)), flush=True)
            if not r['crashed']:
                break
            hit = next((n for n in pend if n == mf or n.lower() == mf.lower()), None)
            if hit:
                shutil.copy2(os.path.join(MAPS, hit), os.path.join(QUAR, hit + '.crashed-' + md5(os.path.join(MAPS, hit))[:8]))
                os.remove(os.path.join(MAPS, hit))
                result['crashed'].append(hit); rec.setdefault('crashed', []).append(hit)
                pend.remove(hit)
                continue
            rec['unknown_mapfile'] = mf
            break
        clear_maps(); clear_log()
        result['batches'].append(rec)
        json.dump(result, open(HERE + '/gate-result.json', 'w'), ensure_ascii=False, indent=1)
    result['all_pass'] = (len(result['crashed']) == 0 and bool(result['batches'])
                          and all(not b.get('ctrl_failed') for b in result['batches']))
    json.dump(result, open(HERE + '/gate-result.json', 'w'), ensure_ascii=False, indent=1)
    clear_maps(); clear_log()
    print('DONE crashed=%d all_pass=%s' % (len(result['crashed']), result['all_pass']), flush=True)

if __name__ == '__main__':
    main()
