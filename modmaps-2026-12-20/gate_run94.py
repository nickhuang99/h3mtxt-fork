#!/usr/bin/env python3
"""Private start-stage gate on display :94 + WINEPREFIX=/home/nick/.wine32-h3m-gate94.
Copied from gate_start_batch.py (gate97), only DISP/PREFIX changed. Never touches :0/:97/gate97.
For each map: clear Maps, clear HD_CRASH_LOG, copy map, launch Heroes3 HD.exe, NEW GAME ->
SINGLE SCENARIO list -> screenshot -> click BEGIN -> screenshot -> wait -> check crash log + alive.
Finally: wineserver -k on gate94, clear Maps, clear crash log.
"""
import os, sys, json, time, shutil, subprocess
G = '/home/nick/.wine32-h3m-gate94/drive_c/GOG Games/HoMM 3 Complete'
MAPS = G + '/Maps'; HERE = os.path.dirname(os.path.abspath(__file__)); SHOTS = os.path.join(HERE, 'gate94-shots')
DISP = ':94'; PREFIX = '/home/nick/.wine32-h3m-gate94'
def clear_log():
    p = G + '/HD_CRASH_LOG.txt'
    if os.path.exists(p): os.remove(p)
def clear_maps():
    for f in os.listdir(MAPS):
        try: os.remove(os.path.join(MAPS, f))
        except Exception: pass
def kill_prefix():
    subprocess.run(['wineserver', '-k'], env={**os.environ, 'WINEPREFIX': PREFIX}, capture_output=True); time.sleep(2)
def xdo(*a, timeout=10):
    return subprocess.run(['xdotool', *a], env={**os.environ, 'DISPLAY': DISP}, capture_output=True, timeout=timeout)
def shot(n):
    subprocess.run(['import', '-display', DISP, '-window', 'root', os.path.join(SHOTS, n)], capture_output=True, timeout=20)
def crash_state():
    p = G + '/HD_CRASH_LOG.txt'
    if not os.path.exists(p): return None
    raw = open(p, 'rb').read(); txt = raw.decode('gbk', 'replace'); mf = ''
    for line in txt.splitlines():
        if 'Map file' in line: mf = line.strip(); break
    return {'size': len(raw), 'mapfile': mf}
def run(mapname):
    clear_maps(); clear_log(); kill_prefix()
    shutil.copy2(os.path.join(HERE, mapname), os.path.join(MAPS, mapname))
    logf = open(os.path.join(SHOTS, 'start94-%s.log' % mapname), 'wb')
    p = subprocess.Popen(['wine', 'Heroes3 HD.exe'], cwd=G,
        env={**os.environ, 'DISPLAY': DISP, 'WINEPREFIX': PREFIX, 'WINEARCH': 'win32'},
        stdout=logf, stderr=subprocess.STDOUT)
    try:
        wid = None
        for _ in range(60):
            time.sleep(1); r = xdo('search', '--name', 'Heroes of Might and Magic III')
            ids = [x for x in r.stdout.decode().split() if x.strip()]
            if ids: wid = ids[-1]; break
        if wid: xdo('windowactivate', wid)
        time.sleep(24); xdo('windowfocus', wid) if wid else None
        xdo('mousemove', '838', '165'); time.sleep(0.4); xdo('click', '1'); time.sleep(4)
        xdo('mousemove', '850', '156'); time.sleep(0.6); xdo('click', '1'); time.sleep(12)
        shot('list-%s.png' % mapname)
        st_list = crash_state()
        if st_list:
            return {'wid': wid, 'list': st_list, 'after_begin': None, 'alive': p.poll() is None}
        xdo('mousemove', '720', '665'); time.sleep(0.5); xdo('click', '1'); time.sleep(25)
        shot('after-begin-%s.png' % mapname)
        st = crash_state(); alive = p.poll() is None
        time.sleep(8)
        st2 = crash_state(); alive2 = p.poll() is None
        shot('after-begin-plus-%s.png' % mapname)
        if st or st2:
            try: shutil.copy2(G + '/HD_CRASH_LOG.txt', os.path.join(SHOTS, 'crash-%s.txt' % mapname))
            except Exception: pass
        return {'wid': wid, 'list': None, 'after_begin': st, 'after_begin_plus8': st2, 'alive': alive, 'alive_plus8': alive2}
    finally:
        kill_prefix(); clear_maps(); clear_log(); logf.close()
if __name__ == '__main__':
    os.makedirs(SHOTS, exist_ok=True)
    res = {}
    for m in sys.argv[1:]:
        res[m] = run(m); print(m, json.dumps(res[m]), flush=True)
        json.dump(res, open(os.path.join(HERE, 'gate94-result.json'), 'w'), indent=1)
