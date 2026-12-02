"""Projector-friendly live demo for the class presentation.

Serves a full-screen page on http://127.0.0.1:8090 that shows, in real time:
  * the actual llama-server loading each model (same settings as the formal runs),
  * the HR21 question asked with the exact v3 prompt and temperature 0,
  * the streamed answer and whether it matches the archived v3 record,
  * whole-card VRAM from nvidia-smi.
Nothing here is pre-rendered: every answer and VRAM number comes from the live run.

Run:  python -X utf8 experiment/demo_video/live_demo.py   (then POST /start, or use record_demo.py)
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP))
import run_suite as v1  # noqa: E402

QID = 'HR21'
V3 = EXP / 'results' / 'v3-20261120-223251'
SEQUENCE = [('27b-iq3', '27B IQ3_M', 'google_gemma-3-27b-it-IQ3_M.gguf', '12.55 GB'),
            ('12b-q8', '12B Q8_0', 'google_gemma-3-12b-it-Q8_0.gguf', '12.51 GB')]

question = next(q for q in map(json.loads, (EXP / 'v2' / 'questions_v3.jsonl').read_text(encoding='utf-8').splitlines())
                if q['id'] == QID)
m = re.match(r'.*?短文：(.*?) 問題：(.*?) (A\. .*)$', question['prompt'])
options = re.findall(r'([ABCD])\. (.*?)(?= [ABCD]\. |$)', m.group(3))
archived = {}
for label, *_ in SEQUENCE:
    with (V3 / label / 'direct.csv').open(encoding='utf-8-sig', newline='') as f:
        archived[label] = next(r['output'].strip() for r in csv.DictReader(f) if r['id'] == QID)

lock = threading.Lock()
state = dict(phase='idle', status='準備中', vram=None, vram_total=None, history=[], loaded=None,
             question=dict(id=QID, passage=m.group(1), question=m.group(2), options=options, answer=question['answer']),
             runs=[], done=False, error=None)
t0 = time.monotonic()


def update(**kw):
    with lock:
        state.update(kw)


def vram_loop():
    p = subprocess.Popen(['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits', '-lms', '250'],
                         stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    for line in p.stdout:
        try:
            used, total = (int(x) for x in line.split(','))
        except ValueError:
            continue
        with lock:
            state['vram'], state['vram_total'] = used, total
            state['history'].append([round(time.monotonic() - t0, 2), used, state['loaded']])
            del state['history'][:-600]


def ask(label):
    payload = dict(model=label, messages=[{'role': 'user', 'content': question['prompt']}], stream=True,
                   temperature=0, max_tokens=128, cache_prompt=False)
    req = Request('http://127.0.0.1:8080/v1/chat/completions', data=json.dumps(payload).encode(),
                  headers={'Content-Type': 'application/json'})
    text, start, first = '', time.monotonic(), None
    with urlopen(req, timeout=120) as resp:
        for raw in resp:
            if not raw.startswith(b'data:') or raw[5:].strip() == b'[DONE]':
                continue
            for ch in json.loads(raw[5:]).get('choices', []):
                c = ch.get('delta', {}).get('content')
                if c:
                    first = first or time.monotonic()
                    text += c
                    with lock:
                        state['runs'][-1]['output'] = text
    return text, round((first - start) * 1000) if first else None


def sequence():
    try:
        v1.stop_existing()
        update(phase='baseline', status='目前沒有載入模型：顯示卡只有桌面與背景程式')
        time.sleep(4)
        for i, (label, name, filename, size) in enumerate(SEQUENCE):
            path = v1.find_model(filename, wait=False)
            with lock:
                state['runs'].append(dict(label=label, name=name, size=size, output='', stage='loading',
                                          archived=archived[label]))
            update(phase='loading', status=f'載入 {name}（權重 {size}）到 GPU…', loaded=name)
            proc = subprocess.Popen([str(v1.SERVER), '-m', str(path), '--alias', label] + v1.SETTINGS,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            v1.wait_healthy(proc)
            time.sleep(2.5)
            with lock:
                state['runs'][-1]['stage'] = 'asking'
                state['runs'][-1]['vram_loaded'] = state['vram']
            update(phase='asking', status=f'{name} 作答中（與正式評測相同提示，temperature 0）')
            time.sleep(1.2)
            out, ttft = ask(label)
            letter = out.strip().upper()
            with lock:
                r = state['runs'][-1]
                r.update(stage='done', ttft=ttft, letter=letter, correct=letter == question['answer'],
                         matches_record=out.strip() == r['archived'])
            update(phase='answered', status=f'{name} 回答 {letter}')
            time.sleep(5.5)
            update(phase='unloading', status=f'關閉 {name}，釋放顯存')
            proc.terminate()
            proc.wait(timeout=30)
            update(loaded=None)
            time.sleep(3)
        update(phase='summary', status='同樣約 12.5 GB 的兩個模型，同一題得到不同答案')
        time.sleep(11)
        update(done=True)
    except Exception as exc:  # show the failure on screen instead of hiding it
        update(error=repr(exc), status='錯誤：' + repr(exc), done=True)


PAGE = (HERE / 'page.html').read_text(encoding='utf-8')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype):
        data = body.encode()
        self.send_response(200)
        self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith('/state'):
            with lock:
                self._send(json.dumps(state, ensure_ascii=False), 'application/json')
        else:
            self._send(PAGE, 'text/html')

    def do_POST(self):
        if self.path == '/start' and state['phase'] == 'idle':
            update(phase='starting')
            threading.Thread(target=sequence, daemon=True).start()
        self._send('{}', 'application/json')


def main():
    threading.Thread(target=vram_loop, daemon=True).start()
    srv = ThreadingHTTPServer(('127.0.0.1', 8090), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print('READY http://127.0.0.1:8090', flush=True)
    while not state['done']:
        time.sleep(0.5)
    time.sleep(3)
    print(json.dumps(dict(runs=state['runs'], error=state['error']), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    with v1.suite_guard():
        main()
