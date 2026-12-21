"""Orchestrate side-by-side real Windows Terminal windows + ffmpeg gdigrab recording.

Usage:
  python -X utf8 v4_record.py --preview   # launch windows, position, zoom, capture 1 screenshot, close
  python -X utf8 v4_record.py             # full live recording of 12B Q4_K_M & 27B IQ3_M
"""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import subprocess as sp
import sys
import time

OUT_DIR = Path(r'F:\LocalLLM\experiment\demo_video')
RAW_VIDEO = OUT_DIR / 'v4_raw.mp4'
TIMELINE_PATH = OUT_DIR / 'v4_timeline.json'
START_SIGNAL = OUT_DIR / 'v4_start.signal'
PREVIEW_IMG = OUT_DIR / 'v4_preview.png'

CAP_W = 1920
CAP_H = 1008  # leaves 72px at bottom for 1920x1080 subtitle bar in post-processing
LEFT_W = 900
RIGHT_W = 1020

LEFT_TITLE = 'LocalLLM 實機推論 (llama-server 127.0.0.1:8080)'
RIGHT_TITLE = 'RTX 5070 Ti 即時監控 (nvidia-smi)'

u = C.windll.user32
dwm = C.windll.dwmapi
u.SetProcessDPIAware()
EnumProc = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

u.ShowWindow.argtypes = [W.HWND, C.c_int]
u.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]
u.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
u.SetForegroundWindow.argtypes = [W.HWND]
u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
dwm.DwmGetWindowAttribute.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]

SW_RESTORE = 9
HWND_TOPMOST = W.HWND(-1)
SWP_SHOWWINDOW = 0x0040
WM_CLOSE = 0x0010
DWMWA_EXTENDED_FRAME_BOUNDS = 9

VK_CONTROL = 0x11
VK_OEM_PLUS = 0xBB
VK_OEM_MINUS = 0xBD
KEYEVENTF_KEYUP = 0x0002


def find_window(fragment: str):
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


def until(fn, seconds: float, what: str):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.2)
    raise TimeoutError(f'Timed out waiting for {what}')


def place_visible_rect(hwnd: int, vx: int, vy: int, vw: int, vh: int):
    """Position window so its visible DWM frame exactly matches (vx, vy, vw, vh)."""
    u.ShowWindow(hwnd, SW_RESTORE)
    # First move roughly into place
    u.SetWindowPos(hwnd, HWND_TOPMOST, vx, vy, vw, vh, SWP_SHOWWINDOW)
    time.sleep(0.35)
    wr = W.RECT()
    er = W.RECT()
    u.GetWindowRect(hwnd, C.byref(wr))
    res = dwm.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, C.byref(er), C.sizeof(er))
    if res == 0:
        dl = er.left - wr.left
        dt = er.top - wr.top
        dr = wr.right - er.right
        db = wr.bottom - er.bottom
        u.SetWindowPos(hwnd, HWND_TOPMOST, vx - dl, vy - dt, vw + dl + dr, vh + dt + db, SWP_SHOWWINDOW)
        time.sleep(0.25)


def send_zoom(hwnd: int, steps: int):
    if steps == 0:
        return
    vk = VK_OEM_PLUS if steps > 0 else VK_OEM_MINUS
    u.SetForegroundWindow(hwnd)
    time.sleep(0.25)
    for _ in range(abs(steps)):
        u.keybd_event(VK_CONTROL, 0, 0, 0)
        u.keybd_event(vk, 0, 0, 0)
        time.sleep(0.05)
        u.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        u.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.12)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--left-zoom', type=int, default=2)
    parser.add_argument('--right-zoom', type=int, default=0)
    args = parser.parse_args()

    for p in (START_SIGNAL, TIMELINE_PATH):
        if p.exists():
            p.unlink()

    # Launch Left Windows Terminal
    sp.Popen([
        'wt.exe', '-w', 'v4_left',
        '--title', LEFT_TITLE, '--suppressApplicationTitle',
        'powershell.exe', '-NoLogo', '-NoProfile', '-Command',
        r'python -X utf8 -u F:\LocalLLM\experiment\demo_video\v4_inference.py',
    ])
    # Launch Right Windows Terminal
    sp.Popen([
        'wt.exe', '-w', 'v4_right',
        '--title', RIGHT_TITLE, '--suppressApplicationTitle',
        'powershell.exe', '-NoLogo', '-NoProfile', '-Command',
        r'python -X utf8 -u F:\LocalLLM\experiment\demo_video\v4_monitor.py',
    ])

    h_left = until(lambda: find_window('LocalLLM 實機推論'), 20, 'Left WT window')
    h_right = until(lambda: find_window('RTX 5070 Ti 即時監控'), 20, 'Right WT window')
    time.sleep(1.5)

    rec = None
    try:
        place_visible_rect(h_left, 0, 0, LEFT_W, CAP_H)
        place_visible_rect(h_right, LEFT_W, 0, RIGHT_W, CAP_H)
        send_zoom(h_left, args.left_zoom)
        send_zoom(h_right, args.right_zoom)
        # Re-apply placement & topmost after zoom
        place_visible_rect(h_left, 0, 0, LEFT_W, CAP_H)
        place_visible_rect(h_right, LEFT_W, 0, RIGHT_W, CAP_H)
        time.sleep(1.5)

        if args.preview:
            sp.run([
                'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                '-f', 'gdigrab', '-framerate', '1', '-draw_mouse', '0',
                '-offset_x', '0', '-offset_y', '0', '-video_size', f'{CAP_W}x{CAP_H}',
                '-i', 'desktop', '-frames:v', '1', str(PREVIEW_IMG),
            ], check=True, creationflags=sp.CREATE_NO_WINDOW)
            print(f'PREVIEW_SAVED {PREVIEW_IMG}', flush=True)
            return

        # Start ffmpeg recording
        rec = sp.Popen(
            [
                'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                '-f', 'gdigrab', '-framerate', '30', '-draw_mouse', '0',
                '-offset_x', '0', '-offset_y', '0', '-video_size', f'{CAP_W}x{CAP_H}',
                '-i', 'desktop',
                '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                str(RAW_VIDEO),
            ],
            stdin=sp.PIPE,
            creationflags=sp.CREATE_NO_WINDOW,
        )
        time.sleep(0.8)
        START_SIGNAL.write_text('go', encoding='utf-8')
        print('RECORDING_STARTED', flush=True)

        # Wait up to 8 minutes for v4_timeline.json
        deadline = time.monotonic() + 480
        while not TIMELINE_PATH.exists():
            if time.monotonic() > deadline:
                raise TimeoutError('Timed out waiting for inference demo to finish')
            if rec.poll() is not None:
                raise RuntimeError(f'ffmpeg exited prematurely with code {rec.returncode}')
            time.sleep(0.5)

        time.sleep(1.0)
        print('RECORDING_DONE', flush=True)
    finally:
        if rec and rec.poll() is None:
            try:
                rec.communicate(b'q', timeout=30)
            except Exception:
                rec.terminate()
        if START_SIGNAL.exists():
            START_SIGNAL.unlink()
        u.PostMessageW(h_left, WM_CLOSE, 0, 0)
        u.PostMessageW(h_right, WM_CLOSE, 0, 0)
        sp.run(['taskkill', '/F', '/IM', 'llama-server.exe'], capture_output=True, creationflags=sp.CREATE_NO_WINDOW)

    if TIMELINE_PATH.exists():
        data = json.loads(TIMELINE_PATH.read_text(encoding='utf-8'))
        print(json.dumps(data, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
