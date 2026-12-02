"""Run the frozen v2 protocol (see PLAN_v2.md) for all three configurations, then llama-bench.

Reuses the v1 server settings, GPU monitor and process handling from run_suite.py unchanged.
Results go to experiment/results/v2-<timestamp>/ ; v1 results are never touched.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from time import perf_counter
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import run_suite as v1  # noqa: E402
import score_v2 as S  # noqa: E402

BASE = 'http://127.0.0.1:8080'
BENCH = v1.ROOT / 'llama.cpp' / 'llama-bench.exe'
QUESTIONS = HERE / 'questions_v2.jsonl'
REASON_SUFFIX = ('請逐步計算。最後一行只寫「FINAL: 答案」，答案為阿拉伯數字，'
                 '可含小數點或負號，不加單位或逗號。')
JSON_SYSTEM = ('你是資料抽取工具。只輸出一個原始 JSON 物件本身：第一個字元必須是 {，'
               '最後一個字元必須是 }。不要使用 ``` 程式碼區塊，不要加任何說明。')
# condition -> (task filter, max_tokens, system prompt, prompt builder)
CONDITIONS = {
    'direct': (None, 128, None, lambda q: q['prompt']),
    'json_system': ('json', 128, JSON_SYSTEM, lambda q: q['prompt']),
    'math_reason': ('math', 1024, None, lambda q: q['question'] + REASON_SUFFIX),
}
FIELDS = ['model', 'condition', 'id', 'task', 'tier', 'group', 'expected', 'output', 'finish_reason',
          'correct', 'final_found', 'raw_parse', 'fenced', 'tolerant_parse', 'root_object', 'schema_ok',
          'field_acc', 'exact_strict', 'exact_tolerant', 'ttft_ms', 'total_ms', 'generation_tps',
          'output_tokens']


def generate(prompt, model, max_tokens, system=None):
    messages = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': prompt}]
    payload = dict(model=model, messages=messages, stream=True, stream_options={'include_usage': True},
                   temperature=0, max_tokens=max_tokens, cache_prompt=False)
    req = Request(f'{BASE}/v1/chat/completions', data=json.dumps(payload).encode(),
                  headers={'Content-Type': 'application/json'})
    pieces, first, timings, usage, finish = [], None, {}, {}, None
    start = perf_counter()
    with urlopen(req, timeout=300) as resp:
        for raw in resp:
            if not raw.startswith(b'data:'):
                continue
            data = raw[5:].strip()
            if data == b'[DONE]':
                break
            ev = json.loads(data)
            if ev.get('error'):
                raise ValueError(str(ev['error']))
            timings.update(ev.get('timings') or {})
            usage.update(ev.get('usage') or {})
            for ch in ev.get('choices', []):
                c = ch.get('delta', {}).get('content')
                if c:
                    first = first or perf_counter()
                    pieces.append(c)
                finish = ch.get('finish_reason') or finish
    if finish is None:
        raise ValueError('stream ended early')
    return dict(output=''.join(pieces), finish_reason=finish,
                ttft_ms='' if first is None else round((first - start) * 1000, 1),
                total_ms=round((perf_counter() - start) * 1000, 1),
                generation_tps=timings.get('predicted_per_second', ''),
                output_tokens=usage.get('completion_tokens', ''))


def grade(cond, q, out):
    row = {k: '' for k in FIELDS[9:18]}
    if q['task'] == 'json':
        r = S.grade_json(out, q['answer'], q['schema'])
        row.update(r)
        row['correct'] = r['exact_strict']
    elif q['task'] == 'choice':
        row['correct'] = S.grade_choice(out, q['answer'])
    elif cond == 'math_reason':
        row['correct'], row['final_found'] = S.grade_math_reason(out, q['answer'])
    else:
        row['correct'] = S.grade_math_direct(out, q['answer'])
    return row


def run_conditions(label, model_dir, questions, limit=None):
    with urlopen(f'{BASE}/v1/models', timeout=15) as r:
        model = json.load(r)['data'][0]['id']
    if model != label:
        raise RuntimeError(f'Expected {label}, server reported {model}')
    generate('Reply with only the digit 1.', model, 8)
    for cond, (task, max_tokens, system, build) in CONDITIONS.items():
        items = [q for q in questions if task is None or q['task'] == task][:limit]
        with (model_dir / f'{cond}.csv').open('x', newline='', encoding='utf-8-sig') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for q in items:
                res = generate(build(q), model, max_tokens, system)
                row = dict(model=label, condition=cond, id=q['id'], task=q['task'], tier=q['tier'],
                           group=q['group'], expected=json.dumps(q['answer'], ensure_ascii=False), **res)
                row.update(grade(cond, q, res['output']))
                w.writerow(row)
                fh.flush()
            print(f'{label} {cond}: {len(items)} done', flush=True)


def bench(label, model_path, out_dir):
    out_dir.mkdir()
    mon = v1.Monitor(out_dir / 'gpu-memory.csv')
    try:
        time.sleep(2)
        mon.phase = 'bench'
        cmd = [str(BENCH), '-m', str(model_path), '-ngl', '99', '-fa', 'on', '-b', '512', '-ub', '128',
               '-p', '512', '-n', '128', '-r', '5', '-o', 'json']
        (out_dir / 'command.json').write_text(json.dumps(cmd, indent=2), encoding='utf-8')
        with (out_dir / 'bench.json').open('w', encoding='utf-8') as so, \
             (out_dir / 'bench.stderr.log').open('w', encoding='utf-8') as se:
            p = subprocess.Popen(cmd, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
            mon.server_pid = p.pid
            if p.wait() != 0:
                raise RuntimeError(f'llama-bench failed for {label}')
    finally:
        mon.stop()
    print(f'{label} bench done', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', type=int, help='only N items per condition, one model, no bench')
    ap.add_argument('--only', choices=[m[0] for m in v1.MODELS])
    ap.add_argument('--skip-bench', action='store_true')
    ap.add_argument('--version', default='v2', choices=['v2', 'v3'], help='question bank / plan version')
    args = ap.parse_args()
    if args.smoke is not None and args.smoke < 1:
        ap.error('--smoke must be positive')
    qfile, plan = HERE / f'questions_{args.version}.jsonl', HERE / f'PLAN_{args.version}.md'
    questions = [json.loads(l) for l in qfile.read_text(encoding='utf-8').splitlines() if l.strip()]
    tag = f'{args.version}smoke' if args.smoke else args.version
    run_dir = v1.EXPERIMENT / 'results' / f'{tag}-{datetime.now():%Y%m%d-%H%M%S}'
    run_dir.mkdir(parents=True)
    print(f'RUN_DIR={run_dir}', flush=True)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    env = dict(created=datetime.now().isoformat(), server_settings=v1.SETTINGS,
               server_version=subprocess.check_output([str(v1.SERVER), '--version'], text=True, stderr=subprocess.STDOUT),
               hardware=subprocess.check_output(['nvidia-smi', '--query-gpu=name,driver_version,memory.total,clocks.max.sm,clocks.max.mem', '--format=csv'], text=True),
               sha256={p.name: sha(p) for p in (qfile, HERE / 'score_v2.py', HERE / 'run_v2.py', plan)},
               conditions={k: dict(task=v[0], max_tokens=v[1], system=v[2]) for k, v in CONDITIONS.items()},
               reason_suffix=REASON_SUFFIX, smoke=args.smoke, only=args.only,
               bench_requested=not (args.smoke or args.skip_bench))
    (run_dir / 'environment.json').write_text(json.dumps(env, ensure_ascii=False, indent=2), encoding='utf-8')
    models = [m for m in v1.MODELS if args.only in (None, m[0])]
    if args.smoke and not args.only:
        models = models[:1]
    v1.stop_existing()
    paths = {}
    for label, filename in models:
        path = v1.find_model(filename, wait=False)
        paths[label] = path
        model_dir = run_dir / label
        model_dir.mkdir()
        mon = v1.Monitor(model_dir / 'gpu-memory.csv')
        proc = None
        try:
            time.sleep(2)
            mon.phase = 'loading'
            cmd = [str(v1.SERVER), '-m', str(path), '--alias', label] + v1.SETTINGS
            (model_dir / 'command.json').write_text(json.dumps(cmd, indent=2), encoding='utf-8')
            with (model_dir / 'server.log').open('w', encoding='utf-8') as log:
                proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
                mon.server_pid = proc.pid
                v1.wait_healthy(proc)
                mon.phase = 'eval'
                run_conditions(label, model_dir, questions, args.smoke)
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)
            mon.stop()
    if not args.smoke and not args.skip_bench:
        for label, path in paths.items():
            bench(label, path, run_dir / label / 'bench')
    subprocess.run([sys.executable, '-I', '-X', 'utf8', str(HERE / 'analyze_v2.py'), str(run_dir)], check=True)
    print('ALL_COMPLETE', flush=True)


if __name__ == '__main__':
    with v1.suite_guard():
        main()
