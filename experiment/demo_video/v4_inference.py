"""Real-machine live benchmark driver for the left PowerShell/Windows Terminal pane.

Loads a real question directly from F:\\LocalLLM\\experiment\\v4\\questions_custom_v4.jsonl
and runs identical llama-server.exe settings for:
  1. 12B Q4_K_M (google_gemma-3-12b-it-Q4_K_M.gguf)
  2. 27B IQ3_M  (google_gemma-3-27b-it-IQ3_M.gguf)
Streams token-by-token from http://127.0.0.1:8080/v1/chat/completions
and logs exact wall-clock timestamps & real metrics to v4_timeline.json.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.request import Request, urlopen

os.system('')  # enable ANSI VT100

ROOT = Path(r'F:\LocalLLM')
SERVER = ROOT / 'llama.cpp' / 'llama-server.exe'
DATASET = ROOT / 'experiment' / 'v4' / 'questions_custom_v4.jsonl'
QID = 'M09'
OUT_DIR = ROOT / 'experiment' / 'demo_video'
TIMELINE_PATH = OUT_DIR / 'v4_timeline.json'
START_SIGNAL = OUT_DIR / 'v4_start.signal'

SETTINGS = [
    '--no-mmproj', '-ngl', 'all', '-c', '2048', '-np', '1', '--fit', 'off',
    '-fa', 'on', '-b', '512', '-ub', '128', '--seed', '42', '--no-cache-prompt',
    '--host', '127.0.0.1', '--port', '8080', '-lv', '2',
]

MODELS = [
    (
        '12b-q4',
        'Gemma-3 12B Q4_K_M',
        r'F:\LocalLLM\huggingface\hub\models--bartowski--google_gemma-3-12b-it-GGUF\snapshots\648e3a36a77c8a9f12d86e741f9dcb9089c769c4\google_gemma-3-12b-it-Q4_K_M.gguf',
        2.5,
    ),
    (
        '27b-iq3',
        'Gemma-3 27B IQ3_M',
        r'F:\LocalLLM\huggingface\hub\models--bartowski--google_gemma-3-27b-it-GGUF\snapshots\4a05c54413bd0d87d77a97af403266f69cec0ee6\google_gemma-3-27b-it-IQ3_M.gguf',
        3.5,
    ),
]

ESC = '\x1b'
RESET = f'{ESC}[0m'
BOLD = f'{ESC}[1m'
DIM = f'{ESC}[2m'
CYAN = f'{ESC}[96m'
GREEN = f'{ESC}[92m'
YELLOW = f'{ESC}[93m'
MAGENTA = f'{ESC}[95m'
WHITE = f'{ESC}[97m'


def load_question(qid: str) -> dict:
    for line in DATASET.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get('id') == qid:
            return item
    raise KeyError(f'Question {qid} not found in {DATASET}')


def sep_line() -> str:
    cols = shutil.get_terminal_size((64, 30)).columns
    return '─' * max(30, cols - 2)


def query_vram_mib() -> int:
    r = subprocess.run(
        ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return -1


def stop_existing():
    subprocess.run(
        ['taskkill', '/F', '/IM', 'llama-server.exe'],
        capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    time.sleep(0.8)


def wait_healthy(proc: subprocess.Popen, timeout: float = 180.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f'llama-server exited early with code {proc.returncode}')
        try:
            with urlopen('http://127.0.0.1:8080/health', timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            pass
        time.sleep(0.25)
    raise TimeoutError('llama-server /health timed out')


def stream_chat(alias: str, prompt: str):
    payload = {
        'model': alias,
        'messages': [{'role': 'user', 'content': prompt}],
        'stream': True,
        'temperature': 0,
        'seed': 42,
        'max_tokens': 1024,
        'cache_prompt': False,
        'timings_per_token': False,
    }
    req = Request(
        'http://127.0.0.1:8080/v1/chat/completions',
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
    )
    text = ''
    timings = None
    usage = None
    t_req = time.monotonic()
    t_first = None
    peak_vram = query_vram_mib()
    last_vram_check = t_req

    with urlopen(req, timeout=300) as resp:
        for raw in resp:
            if not raw.startswith(b'data:'):
                continue
            body = raw[5:].strip()
            if body == b'[DONE]':
                break
            chunk = json.loads(body.decode('utf-8'))
            if 'timings' in chunk and chunk['timings']:
                timings = chunk['timings']
            if 'usage' in chunk and chunk['usage']:
                usage = chunk['usage']
            for ch in chunk.get('choices', []):
                delta = ch.get('delta', {}).get('content')
                if delta:
                    if t_first is None:
                        t_first = time.monotonic()
                    text += delta
                    sys.stdout.write(delta)
                    sys.stdout.flush()
            now = time.monotonic()
            if now - last_vram_check >= 0.5:
                v = query_vram_mib()
                if v > peak_vram:
                    peak_vram = v
                last_vram_check = now

    t_end = time.monotonic()
    v = query_vram_mib()
    if v > peak_vram:
        peak_vram = v

    gen_sec = (t_end - t_first) if t_first else (t_end - t_req)
    total_sec = t_end - t_req
    tps = None
    n_tokens = None
    if timings:
        tps = timings.get('predicted_per_second')
        n_tokens = timings.get('predicted_n')
    if n_tokens is None and usage:
        n_tokens = usage.get('completion_tokens')
    if tps is None and n_tokens and gen_sec > 0:
        tps = n_tokens / gen_sec

    return {
        'text': text,
        'timings': timings,
        'usage': usage,
        'tokens': n_tokens,
        'tps': round(tps, 2) if tps is not None else None,
        'gen_sec': round(gen_sec, 2),
        'total_sec': round(total_sec, 2),
        'ttft_ms': round((t_first - t_req) * 1000) if t_first else None,
        'peak_vram_mib': peak_vram,
    }


def main():
    q = load_question(QID)
    stop_existing()
    sys.stdout.write(f'{ESC}[2J{ESC}[H')
    print(f'{BOLD}{CYAN}PS F:\\LocalLLM> v4 正式題庫實機評測 (llama-server){RESET}')
    print(f'{DIM}  Dataset : experiment\\v4\\questions_custom_v4.jsonl ({q["id"]} / {q["task"]}){RESET}')
    print(f'{DIM}{sep_line()}{RESET}')
    print(f'{DIM}等待錄影器就緒...{RESET}', flush=True)

    wait_start = time.monotonic()
    while not START_SIGNAL.exists() and (time.monotonic() - wait_start) < 60:
        time.sleep(0.1)

    t0 = time.monotonic()
    events = []
    results = []

    def mark(name: str, extra=None):
        ev = {'event': name, 't': round(time.monotonic() - t0, 3)}
        if extra:
            ev.update(extra)
        events.append(ev)

    mark('record_start')
    time.sleep(1.5)

    for idx, (alias, title, model_path, hold_sec) in enumerate(MODELS):
        fname = Path(model_path).name
        sys.stdout.write(f'{ESC}[2J{ESC}[H')
        print(f'{BOLD}{CYAN}PS F:\\LocalLLM> [{idx + 1}/2] {title}{RESET}')
        print(f'{DIM}  llama-server.exe -m {fname} --alias {alias}{RESET}')
        print(f'{DIM}  --no-mmproj -ngl all -c 2048 -np 1 --fit off -fa on -b 512 -ub 128 --seed 42 --no-cache-prompt{RESET}')
        print(f'{DIM}{sep_line()}{RESET}', flush=True)
        print(f'{YELLOW}▶ Loading model to RTX 5070 Ti...{RESET}', flush=True)

        mark(f'{alias}_load_start')
        t_load0 = time.monotonic()
        proc = subprocess.Popen(
            [str(SERVER), '-m', model_path, '--alias', alias] + SETTINGS,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            wait_healthy(proc)
            load_sec = round(time.monotonic() - t_load0, 2)
            time.sleep(1.0)
            vram_loaded = query_vram_mib()
            mark(f'{alias}_loaded', {'load_sec': load_sec, 'vram_loaded_mib': vram_loaded})

            print(
                f'{GREEN}✓ Server READY ({load_sec:.1f}s) | '
                f'VRAM: {vram_loaded / 1024:.2f} GB ({vram_loaded:,} MiB){RESET}',
                flush=True,
            )
            time.sleep(2.5)

            print(f'{DIM}{sep_line()}{RESET}')
            print(
                f'{BOLD}{MAGENTA}[{q["id"]} | {q["task"]}]{RESET} '
                f'{DIM}questions_custom_v4.jsonl (temp=0, seed=42, max_tokens=1024){RESET}'
            )
            print(f'  {WHITE}{q["question"]}{RESET}')
            print(f'{DIM}{sep_line()}{RESET}')
            print(f'{BOLD}{GREEN}▶ {title} Output:{RESET}', flush=True)

            mark(f'{alias}_gen_start')
            res = stream_chat(alias, q['prompt'])
            mark(f'{alias}_gen_end', {
                'tps': res['tps'],
                'tokens': res['tokens'],
                'gen_sec': res['gen_sec'],
                'peak_vram_mib': res['peak_vram_mib'],
            })

            m = re.search(r'FINAL:\s*([0-9.\-]+)', res['text'])
            extracted = m.group(1) if m else None
            passed = (extracted == str(q['answer']))
            verdict = f'{BOLD}{GREEN}PASS{RESET}' if passed else f'{BOLD}{YELLOW}FAIL{RESET}'

            print()
            print(f'{DIM}{sep_line()}{RESET}')
            print(
                f'{BOLD}{CYAN}[Benchmark Result]{RESET} {verdict}  '
                f'{WHITE}Expected: {q["answer"]} | Got: FINAL: {extracted}{RESET}'
            )
            print(
                f'  {WHITE}Speed: {BOLD}{GREEN}{res["tps"]} tokens/s{RESET} '
                f'{DIM}({res["tokens"]} tok / {res["gen_sec"]}s){RESET}  |  '
                f'{WHITE}Peak VRAM: {YELLOW}{res["peak_vram_mib"] / 1024:.2f} GB{RESET}',
                flush=True,
            )

            res_summary = {
                'qid': q['id'],
                'expected': str(q['answer']),
                'alias': alias,
                'title': title,
                'load_sec': load_sec,
                'vram_loaded_mib': vram_loaded,
                'peak_vram_mib': res['peak_vram_mib'],
                'tps': res['tps'],
                'tokens': res['tokens'],
                'gen_sec': res['gen_sec'],
                'ttft_ms': res['ttft_ms'],
                'extracted': extracted,
                'passed': passed,
                'text': res['text'],
            }
            results.append(res_summary)

            time.sleep(hold_sec)
            mark(f'{alias}_hold_end')
        finally:
            if idx == 0:
                print(f'\n{YELLOW}▶ Stopping {title}, switching to 27B IQ3_M...{RESET}', flush=True)
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
            if idx == 0:
                time.sleep(1.5)

    mark('record_end')
    TIMELINE_PATH.write_text(
        json.dumps({'qid': q['id'], 'expected': str(q['answer']), 'events': events, 'results': results},
                   ensure_ascii=False, indent=2),
        encoding='utf-8',
    )


if __name__ == '__main__':
    main()
