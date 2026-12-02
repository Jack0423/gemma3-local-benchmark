"""Analyze a v2 run directory -> summary_v2.json and 報告_v2.md (pre-registered analysis, PLAN_v2.md)."""
import csv
import argparse
from datetime import datetime
import hashlib
import json
from math import comb
from pathlib import Path
import random
import statistics

MODELS = ['12b-q4', '12b-q8', '27b-iq3']
COMPARISONS = [('27b-iq3', '12b-q8', '主比較'), ('12b-q8', '12b-q4', '次要'), ('27b-iq3', '12b-q4', '次要')]


def load(run, model, cond):
    p = run / model / f'{cond}.csv'
    if not p.exists():
        return []
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def mcnemar(a, b):
    ids = [i for i in a if a[i] != b[i]]
    x = sum(a[i] for i in ids)
    n = len(ids)
    k = min(x, n - x)
    p = min(1.0, 2 * sum(comb(n, j) for j in range(k + 1)) / 2 ** n) if n else 1.0
    return x, n - x, p


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = running
    return adj


def cluster_ci(a, b, groups, reps=10000, seed=20261121):
    by = {}
    for i, g in groups.items():
        by.setdefault(g, []).append(a[i] - b[i])
    clusters = list(by.values())
    rng = random.Random(seed)
    diffs = []
    for _ in range(reps):
        s = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        n = sum(len(c) for c in s)
        diffs.append(sum(sum(c) for c in s) / n)
    diffs.sort()
    return diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1], len(clusters)


def med(rows, field):
    v = [float(r[field]) for r in rows if r.get(field) not in ('', None)]
    return statistics.median(v) if v else None


def main(run, destination=None):
    env = json.loads((run / 'environment.json').read_text(encoding='utf-8'))
    ver = run.name.split('-')[0].replace('smoke', '')
    if destination is None:
        existing = any((run / name).exists() for name in (f'summary_{ver}.json', f'報告_{ver}.md'))
        destination = run / datetime.now().strftime('analysis-%Y%m%d-%H%M%S-%f') if existing else run
    bank = Path(__file__).with_name(f'questions_{ver}.jsonl')
    if hashlib.sha256(bank.read_bytes()).hexdigest() != env['sha256'][bank.name]:
        raise ValueError('Question bank hash differs from the recorded run')
    questions = [json.loads(line) for line in bank.read_text(encoding='utf-8').splitlines()]
    if len({q['id'] for q in questions}) != len(questions):
        raise ValueError('Duplicate question IDs')
    data = {m: {c: load(run, m, c) for c in ('direct', 'json_system', 'math_reason')} for m in MODELS}
    models = [m for m in MODELS if (run / m).is_dir()]
    expected_models = [env['only']] if env.get('only') else ([MODELS[0]] if env.get('smoke') else MODELS)
    if not models or ('only' in env and models != expected_models):
        raise ValueError(f'Unexpected configuration directories: {models}, expected {expected_models}')
    for m in models:
        for cond, task in [('direct', None), ('math_reason', 'math'), ('json_system', 'json')]:
            wanted = [q for q in questions if task is None or q['task'] == task][:env['smoke']]
            rows = data[m][cond]
            if len(rows) != len(wanted):
                raise ValueError(f'{m}/{cond}: expected {len(wanted)} answers, found {len(rows)}')
            for row, q in zip(rows, wanted):
                if (row['model'] != m or row['condition'] != cond or
                    any(row[k] != q[k] for k in ('id', 'task', 'group', 'tier')) or
                    json.loads(row['expected']) != q['answer'] or row['correct'] not in ('0', '1')):
                    raise ValueError(f'{m}/{cond}: answer metadata differs at {q["id"]}')
    out = dict(run=str(run), models={}, comparisons=[], bench={})
    L = [f'# {ver} 結果報告', '', f'結果資料夾：`{run}`', f'依 `PLAN_{ver}.md` 指定的分析產生；所有原始作答在各模型的 CSV。', '']

    # ---- descriptive tables
    L += ['## 1. 各條件、各層級正確數', '', '| 配置 | direct 數學 v1題 | direct 數學 新難題 | reason 數學 v1題 | reason 數學 新難題 | 閱讀 v1題 | 閱讀 新難題 | JSON direct 嚴格 | JSON system 嚴格 | direct 全 230（v1 相容） |', '|---|' + '---:|' * 9]
    core = {}
    for m in models:
        d, js, mr = data[m]['direct'], data[m]['json_system'], data[m]['math_reason']
        c = lambda rows, **kw: (sum(int(r['correct']) for r in rows if all(r[k] == v for k, v in kw.items())),
                                sum(1 for r in rows if all(r[k] == v for k, v in kw.items())))
        f = lambda t: f'{t[0]}/{t[1]}'
        row = dict(
            direct_math_reg=c(d, task='math', tier='regression'), direct_math_hard=c(d, task='math', tier='hard'),
            reason_math_reg=c(mr, tier='regression'), reason_math_hard=c(mr, tier='hard'),
            choice_reg=c(d, task='choice', tier='regression'), choice_hard=c(d, task='choice', tier='hard'),
            json_direct=c(d, task='json'), json_system=c(js), direct_all=c(d))
        out['models'][m] = {k: list(v) for k, v in row.items()}
        L.append(f'| {m} | ' + ' | '.join(f(v) for v in row.values()) + ' |')
        items = {r['id']: int(r['correct']) for r in mr}
        items.update({r['id']: int(r['correct']) for r in d if r['task'] == 'choice'})
        items.update({r['id']: int(r['correct']) for r in js})
        core[m] = items
    groups = {r['id']: r['group'] for r in data[models[0]]['direct']}

    L += ['', '## 2. 主要終點：v2 核心分數（230 題）', '',
          '組成：數學 100 題用 math_reason，閱讀 80 題用 direct，JSON 50 題用 json_system 的嚴格完整正確。', '',
          '| 配置 | 核心分數 | 正確率 |', '|---|---:|---:|']
    for m in models:
        s = sum(core[m].values())
        out['models'][m]['core'] = [s, len(core[m])]
        L.append(f'| {m} | {s}/{len(core[m])} | {s / len(core[m]):.1%} |')
    comps = COMPARISONS if len(models) == len(MODELS) and not env['smoke'] else []
    raw = [mcnemar(core[a], core[b]) for a, b, _ in comps]
    adj = holm([r[2] for r in raw])
    L += ['', '| 比較（前 vs 後） | 類型 | 正確率差 | 群組 bootstrap 95% CI | 前者獨對 | 後者獨對 | 精確 McNemar p | Holm p |', '|---|---|---:|---|---:|---:|---:|---:|']
    for (a, b, t), (x, y, p), pa in zip(comps, raw, adj):
        diff = (sum(core[a].values()) - sum(core[b].values())) / len(core[a])
        lo, hi, ng = cluster_ci(core[a], core[b], groups)
        out['comparisons'].append(dict(first=a, second=b, kind=t, diff=diff, ci95=[lo, hi], clusters=ng,
                                       first_only=x, second_only=y, p=p, p_holm=pa))
        L.append(f'| {a} vs {b} | {t} | {diff:+.1%} | [{lo:+.1%}, {hi:+.1%}] | {x} | {y} | {p:.4f} | {pa:.4f} |')
    prim = out['comparisons'][0] if out['comparisons'] else None
    if prim:
        win = prim['p_holm'] < 0.05 and prim['ci95'][0] > 0
        L += ['', f'群組數 {prim["clusters"]}。依事前判準（Holm p < 0.05 且 CI 不含 0），主比較'
              + ('**達到**判準，可寫 27B IQ3_M 在本題庫與條件下優於 12B Q8_0。' if win else '**未達**判準，只報觀察差與區間，不宣稱任一配置較好。')]

    # ---- JSON layers
    L += ['', '## 3. JSON 分層指標（分母 50）', '', '| 配置 | 條件 | 原始可解析 | 有外框 | 去外框可解析 | 根為物件 | schema 符合 | 欄位正確率 | 完整正確（嚴格） | 完整正確（去外框） |', '|---|---|' + '---:|' * 8]
    for m in models:
        for cond, rows in (('direct', [r for r in data[m]['direct'] if r['task'] == 'json']), ('json_system', data[m]['json_system'])):
            if not rows:
                continue
            s = lambda k: sum(float(r[k]) for r in rows)
            layer = {k: s(k) for k in ('raw_parse', 'fenced', 'tolerant_parse', 'root_object', 'schema_ok', 'field_acc', 'exact_strict', 'exact_tolerant')}
            out['models'][m][f'json_layers_{cond}'] = layer
            L.append(f'| {m} | {cond} | {layer["raw_parse"]:.0f} | {layer["fenced"]:.0f} | {layer["tolerant_parse"]:.0f} | {layer["root_object"]:.0f} | {layer["schema_ok"]:.0f} | {layer["field_acc"] / len(rows):.1%} | {layer["exact_strict"]:.0f} | {layer["exact_tolerant"]:.0f} |')

    # ---- reasoning diagnostics
    L += ['', '## 4. 數學 reasoning 條件診斷', '', '| 配置 | 找到 FINAL 行 | 長度截斷 | 輸出 token 中位數 | 生成速度中位數 token/s |', '|---|---:|---:|---:|---:|']
    for m in models:
        mr = data[m]['math_reason']
        if not mr:
            continue
        L.append(f'| {m} | {sum(int(r["final_found"]) for r in mr)}/{len(mr)} | {sum(r["finish_reason"] == "length" for r in mr)} | {med(mr, "output_tokens"):.0f} | {med(mr, "generation_tps"):.1f} |')

    # ---- bench
    L += ['', '## 5. llama-bench 吞吐量（與品質分開；-ngl 99 -fa on -b 512 -ub 128，5 次）', '',
          '| 配置 | pp512 token/s（平均 ± 標準差） | tg128 token/s（平均 ± 標準差） | bench 期間整卡最高 MiB | 背景中位數 MiB | 程序專用最高 MiB | 程序共用最高 MiB |', '|---|---:|---:|---:|---:|---:|---:|']
    for m in models:
        bdir = run / m / 'bench'
        if not bdir.exists() and not env.get('bench_requested'):
            continue
        entries = json.loads((bdir / 'bench.json').read_text(encoding='utf-8'))
        expected_tests = {(512, 0): 'pp512', (0, 128): 'tg128'}
        res = {}
        for e in entries:
            key = expected_tests[(e['n_prompt'], e['n_gen'])]
            if key in res or len(e['samples_ns']) != 5:
                raise ValueError(f'{m}: unexpected bench repetitions for {key}')
            res[key] = (e['avg_ts'], e['stddev_ts'])
        if set(res) != set(expected_tests.values()):
            raise ValueError(f'{m}: incomplete bench results')
        with (bdir / 'gpu-memory.csv').open(encoding='utf-8-sig', newline='') as f:
            g = list(csv.DictReader(f))
        base = [int(r['gpu_used_mib']) for r in g if r['phase'] == 'baseline']
        bench_rows = [r for r in g if r['phase'] == 'bench']
        num = lambda k: [float(r[k]) for r in bench_rows if r[k] != '']
        info = dict(res, peak=max(int(r['gpu_used_mib']) for r in bench_rows) if bench_rows else None,
                    baseline=statistics.median(base) if base else None,
                    dedicated=max(num('server_dedicated_mib'), default=None), shared=max(num('server_shared_mib'), default=None))
        out['bench'][m] = info
        fmt = lambda t: f'{t[0]:.1f} ± {t[1]:.1f}' if t else '—'
        L.append(f'| {m} | {fmt(res.get("pp512"))} | {fmt(res.get("tg128"))} | {info["peak"]} | {info["baseline"]} | {info["dedicated"]} | {info["shared"]} |')

    L += ['', '## 6. 解讀限制', '',
          '- 題庫為自編繁中題，非外部驗證基準；新難題沒有獨立開發集，但在任何 v2 作答前凍結。',
          '- math_reason 同時改變提示與生成預算，差異不能歸因於單一因素。',
          '- temperature 0 下重跑不增加品質樣本；統計單位是題目，bootstrap 以短文／模板為群組。',
          '- llama-bench 不含 HTTP、tokenization、sampling 開銷，與端到端延遲分開解讀。',
          '- 背景程式未強制關閉；背景顯存已記錄。']
    if env['smoke']:
        L = [f'# {ver} 流程抽測', '', f'每個條件最多取前 {env["smoke"]} 題。', '']
        for m in models:
            L.extend(f'- {m} / {cond}：{sum(int(r["correct"]) for r in rows)}/{len(rows)}'
                     for cond, rows in data[m].items())
    if not out['bench'] and not env['smoke']:
        bench_start = next(i for i, line in enumerate(L) if line.startswith('## 5.'))
        bench_end = next(i for i, line in enumerate(L) if line.startswith('## 6.'))
        L[bench_start:bench_end] = ['## 5. 吞吐量', '', '本次沒有吞吐量測量紀錄。', '']
    destination.mkdir(parents=True, exist_ok=True)
    (destination / f'summary_{ver}.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    (destination / f'報告_{ver}.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L))
    print(f'Analysis saved to {destination}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    main(args.run, args.output_dir)
