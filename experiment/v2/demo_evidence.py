"""Run three fixed v3 examples per configuration and save fresh, auditable evidence."""
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import urlopen

import run_v2 as runner

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / 'results' / 'v3-20261120-223251'
CASES = [('FM08', 'direct'), ('FM08', 'math_reason'), ('HR21', 'direct'),
         ('FJ01', 'direct'), ('FJ01', 'json_system')]


def main():
    bank = HERE / 'questions_v3.jsonl'
    questions = {q['id']: q for q in map(json.loads, bank.read_text(encoding='utf-8').splitlines())}
    digest = hashlib.sha256(bank.read_bytes()).hexdigest()
    assert digest == json.loads((BASELINE / 'environment.json').read_text(encoding='utf-8'))['sha256'][bank.name]
    dest = HERE.parent / 'results' / datetime.now().strftime('demo-%Y%m%d-%H%M%S')
    dest.mkdir()
    print(dest, flush=True)
    with (dest / 'events.jsonl').open('x', encoding='utf-8') as record:
        def emit(kind, **fields):
            data = dict(time=datetime.now().astimezone().isoformat(timespec='milliseconds'), event=kind, **fields)
            record.write(json.dumps(data, ensure_ascii=False) + '\n')
            record.flush()
            print(kind, fields.get('model', ''), fields.get('id', ''), flush=True)
        hardware = subprocess.check_output(['nvidia-smi', '--query-gpu=name,driver_version,memory.total',
                                            '--format=csv,noheader'], text=True).strip()
        emit('environment', gpu=hardware, bank=bank.name, sha256=digest)
        for model, filename in runner.v1.MODELS:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            settings = runner.v1.SETTINGS.copy()
            settings[settings.index('--port') + 1] = str(port)
            runner.BASE = f'http://127.0.0.1:{port}'
            cmd = [str(runner.v1.SERVER), '-m', str(runner.v1.find_model(filename, wait=False)),
                   '--alias', model, *settings]
            with (dest / f'{model}.log').open('x', encoding='utf-8') as log:
                proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                try:
                    emit('load', model=model, command=cmd, pid=proc.pid)
                    deadline = time.monotonic() + 180
                    while time.monotonic() < deadline and proc.poll() is None:
                        try:
                            with urlopen(runner.BASE + '/v1/models', timeout=2) as r:
                                served = json.load(r)['data'][0]['id']
                            if served == model:
                                break
                        except OSError:
                            pass
                        time.sleep(0.4)
                    else:
                        raise RuntimeError(f'{model} failed to start; see {log.name}')
                    emit('ready', model=model, endpoint=runner.BASE, served=served)
                    runner.generate('Reply with only the digit 1.', model, 8)
                    for qid, cond in CASES:
                        q = questions[qid]
                        _, budget, system, build = runner.CONDITIONS[cond]
                        emit('request', model=model, id=qid, condition=cond, prompt=build(q),
                             system=system, max_tokens=budget)
                        result = runner.generate(build(q), model, budget, system)
                        grade = runner.grade(cond, q, result['output'])
                        with (BASELINE / model / f'{cond}.csv').open(encoding='utf-8-sig', newline='') as f:
                            old = next(r for r in csv.DictReader(f) if r['id'] == qid)
                        emit('answer', model=model, id=qid, condition=cond, expected=q['answer'],
                             **result, grade=grade, same_text=old['output'] == result['output'])
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                    proc.wait(timeout=30)
        emit('complete', requests=len(CASES) * len(runner.v1.MODELS))


if __name__ == '__main__':
    with runner.v1.suite_guard():
        main()

