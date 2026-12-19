#!/usr/bin/env python3
"""Private gate for this run: DISPLAY=:91, WINEPREFIX=/home/nick/.wine32-h3m-gate91.
Never touches :0 / :97 / .wine32-h3m-gate97 / other workers' displays."""
import os, sys, json, time, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
MODMAPS = os.path.join(ART, 'modmaps')
SHOTS = os.path.join(ART, 'gate-shots')
os.makedirs(SHOTS, exist_ok=True)
DISP = ':91'
PREFIX = '/home/nick/.wine32-h3m-gate91'
G = PREFIX + '/drive_c/GOG Games/HoMM 3 Complete'
MAPS = G + '/Maps'
CTRL = '/home/nick/workspace/h3m-i18n/ctrl-crash-samples/NEW_heroesportal_xied.h3m.ctrl-7e2cb353'
MAPS3 = ['Avalon-The-Holy-Grail-surprise.h3m', 'Battles-of-Arcana-surprise.h3m', 'The-Lost-Treasure-surprise.h3m']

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
def xdo(*a, timeout=10):
    return subprocess.run(['xdotool', *a], env={**os.environ, 'DISPLAY': DISP}, capture_output=True, timeout=timeout)
def shot(n):
    subprocess.run(['import', '-display', DISP, '-window', 'root', os.path.join(SHOTS, n)], capture_output=True, timeout=20)
def crash_state():
    p = G + '/HD_CRASH_LOG.txt'
    if not os.path.exists(p): return None
    raw = open(p, 'rb').read()
    txt = raw.decode('gbk', 'replace')
    mf = ''
    for line in txt.splitlines():
        if 'Map file' in line: mf = line.strip(); break
    return {'size': len(raw), 'mapfile': mf}
def run(label, go_begin):
    clear_log(); kill_prefix()
    logf = open(os.path.join(SHOTS, 'gwine-%s.log' % label), 'wb')
    p = subprocess.Popen(['wine', 'Heroes3 HD.exe'], cwd=G,
                         env={**os.environ, 'DISPLAY': DISP, 'WINEPREFIX': PREFIX, 'WINEARCH': 'win32'},
                         stdout=logf, stderr=subprocess.STDOUT)
    res = {'label': label}
    try:
        wid = None
        for _ in range(60):
            time.sleep(1); r = xdo('search', '--name', 'Heroes of Might and Magic III')
            ids = [x for x in r.stdout.decode().split() if x.strip()]
            if ids: wid = ids[-1]; break
            if p.poll() is not None: break
        res['wid'] = wid
        if wid: xdo('windowactivate', wid)
        time.sleep(18); xdo('windowfocus', wid) if wid else None
        xdo('mousemove', '838', '165'); time.sleep(0.4); xdo('click', '1'); time.sleep(4)
        xdo('mousemove', '850', '156'); time.sleep(0.6); xdo('click', '1'); time.sleep(12)
        shot('list-%s.png' % label)
        res['list_crash'] = crash_state()
        res['list_alive'] = p.poll() is None
        if not go_begin or res['list_crash']:
            return res
        xdo('mousemove', '720', '665'); time.sleep(0.5); xdo('click', '1'); time.sleep(25)
        shot('begin-%s.png' % label)
        res['begin_crash'] = crash_state()
        res['begin_alive'] = p.poll() is None
        time.sleep(8)
        shot('begin2-%s.png' % label)
        res['begin2_crash'] = crash_state()
        res['begin2_alive'] = p.poll() is None
        if res['begin2_crash']:
            shutil.copy2(G + '/HD_CRASH_LOG.txt', os.path.join(SHOTS, 'crash-%s.txt' % label))
        return res
    finally:
        kill_prefix(); logf.close()

def main():
    out = {'display': DISP, 'prefix': PREFIX, 'ts': time.strftime('%F %T'), 'ctrl': None, 'maps': {}}
    clear_maps()
    shutil.copy2(CTRL, os.path.join(MAPS, 'NEW_heroesportal_xied.h3m'))
    out['ctrl'] = run('ctrl', go_begin=False)
    print('CTRL', json.dumps(out['ctrl']), flush=True)
    clear_maps()
    out['ctrl_ok'] = bool(out['ctrl'].get('list_crash')) and 'xied' in (out['ctrl']['list_crash'].get('mapfile', '').lower())
    if not out['ctrl_ok']:
        json.dump(out, open(os.path.join(ART, 'gate-result-surprise.json'), 'w'), indent=1)
        print('CTRL_FAILED'); return
    for m in MAPS3:
        clear_maps(); clear_log()
        shutil.copy2(os.path.join(MODMAPS, m), os.path.join(MAPS, m))
        r = run(m.replace('.h3m', ''), go_begin=True)
        out['maps'][m] = r
        print(m, json.dumps(r), flush=True)
        clear_maps(); clear_log()
    kill_prefix(); clear_maps(); clear_log()
    out['no_crash'] = {m: (not r.get('list_crash')) and (not r.get('begin_crash')) and (not r.get('begin2_crash')) for m, r in out['maps'].items()}
    out['all_ok'] = out['ctrl_ok'] and all(out['no_crash'].values())
    json.dump(out, open(os.path.join(ART, 'gate-result-surprise.json'), 'w'), indent=1)
    print('DONE', json.dumps({'ctrl_ok': out['ctrl_ok'], 'no_crash': out['no_crash'], 'all_ok': out['all_ok']}), flush=True)

if __name__ == '__main__':
    main()
