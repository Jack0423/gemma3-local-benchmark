"""Open the live demo page in an Edge app window, record that window with ffmpeg, then run the demo.

Output: F:\\LocalLLM\\期末繳交\\上台展示影片.mp4 (plus a raw copy in this folder).
"""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
RAW = HERE / 'demo_raw.mp4'
FINAL = ROOT / '期末繳交' / '上台展示影片.mp4'
CLIENT_W, CLIENT_H = 1408, 792  # physical capture size (16:9); fits a 1440x900 desktop
SCALE = CLIENT_W / 1600          # page is laid out for a 1600x900 CSS viewport

u = C.windll.user32
u.SetProcessDPIAware()
EnumProc = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


def find_window(fragment):
    found = []
    def cb(h, _):
        n = u.GetWindowTextLengthW(h)
        if n and u.IsWindowVisible(h):
            buf = C.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            if fragment in buf.value:
                found.append(h)
        return True
    u.EnumWindows(EnumProc(cb), 0)
    return found[0] if found else None


def until(fn, seconds, what):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.25)
    raise TimeoutError(what)


demo = sp.Popen([sys.executable, '-X', 'utf8', '-u', str(HERE / 'live_demo.py')], stdout=sp.PIPE, text=True,
                encoding='utf-8')
assert 'READY' in demo.stdout.readline()
profile = tempfile.mkdtemp(prefix='edge-demo-')
# InPrivate + no sync: a normal profile pops up an Edge sign-in/sync dialog showing the account email.
edge = sp.Popen([EDGE, '--inprivate', '--disable-sync', '--app=http://127.0.0.1:8090', f'--user-data-dir={profile}', '--no-first-run',
                 '--no-default-browser-check', f'--window-size={CLIENT_W + 16},{CLIENT_H + 40}',
                 '--window-position=0,0', f'--force-device-scale-factor={SCALE}'])
rec = None
try:
    h = until(lambda: find_window('LocalLLM Live Demo'), 30, 'Edge window')
    u.ShowWindow(h, 9)
    rc, wr, pt = W.RECT(), W.RECT(), W.POINT(0, 0)
    for _ in range(3):  # converge so the client area is exactly CLIENT_W x CLIENT_H
        u.GetClientRect(h, C.byref(rc))
        u.GetWindowRect(h, C.byref(wr))
        ww = (wr.right - wr.left) + CLIENT_W - rc.right
        wh = (wr.bottom - wr.top) + CLIENT_H - rc.bottom
        u.SetWindowPos(h, -1, 0, 0, ww, wh, 0x0040)  # topmost
        time.sleep(0.8)
    u.SetForegroundWindow(h)
    time.sleep(3)
    u.GetClientRect(h, C.byref(rc))
    u.ClientToScreen(h, C.byref(pt))
    w, ht = rc.right // 2 * 2, rc.bottom // 2 * 2
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    print('capture', pt.x, pt.y, w, ht, 'screen', sw, sh, flush=True)
    if pt.x < 0 or pt.y < 0 or pt.x + w > sw or pt.y + ht > sh:
        raise RuntimeError('capture area outside the screen')
    rec = sp.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'gdigrab', '-framerate', '30',
                    '-draw_mouse', '0', '-offset_x', str(pt.x), '-offset_y', str(pt.y), '-video_size', f'{w}x{ht}',
                    '-i', 'desktop', '-vf', 'scale=1920:-2:flags=lanczos,setsar=1', '-c:v', 'libx264', '-crf', '18',
                    '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(RAW)],
                   stdin=sp.PIPE, creationflags=sp.CREATE_NO_WINDOW)
    time.sleep(1.5)
    urlopen(Request('http://127.0.0.1:8090/start', data=b'', method='POST'), timeout=5).read()
    result = demo.stdout.read()  # returns when the sequence is done
    print(result, flush=True)
finally:
    if rec and rec.poll() is None:
        rec.communicate(b'q', timeout=60)
    edge.terminate()
    sp.run(['taskkill', '/F', '/T', '/PID', str(edge.pid)], capture_output=True)
    demo.wait(timeout=30)
    shutil.rmtree(profile, ignore_errors=True)
FINAL.parent.mkdir(exist_ok=True)
shutil.copyfile(RAW, FINAL)
print('saved', FINAL, flush=True)
