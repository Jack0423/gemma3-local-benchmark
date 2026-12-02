"""Regrade frozen v2/v3 CSVs and check archived summaries without modifying runs."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import analyze_v2 as analysis
import run_v2 as runner


def cluster_sign_test(deltas):
    # Within each cluster swap the two configurations as a unit. Dynamic
    # programming gives the exact sign-flip distribution, including ties.
    counts = Counter({0: 1})
    for change in (abs(d) for d in deltas if d):
        new = Counter()
        for total, ways in counts.items():
            new[total + change] += ways
            new[total - change] += ways
        counts = new
    observed = abs(sum(deltas))
    return sum(n for s, n in counts.items() if abs(s) >= observed) / sum(counts.values())


def audit(run):
    version = run.name.split('-')[0]
    bank = runner.HERE / f'questions_{version}.jsonl'
    env = json.loads((run / 'environment.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(bank.read_bytes()).hexdigest() == env['sha256'][bank.name]
    qlist = [json.loads(line) for line in bank.read_text(encoding='utf-8').splitlines()]
    summary = json.loads((run / f'summary_{version}.json').read_text(encoding='utf-8'))
    totals, core, checked = {}, {}, 0
    for model in analysis.MODELS:
        scores = {}
        for cond, (task, *_) in runner.CONDITIONS.items():
            with (run / model / f'{cond}.csv').open(encoding='utf-8-sig', newline='') as fh:
                rows = list(csv.DictReader(fh))
            expected = [q for q in qlist if task is None or task == q['task']]
            assert len(rows) == len(expected)
            for r, q in zip(rows, expected):
                assert all(r[k] == q[k] for k in ('id', 'task', 'tier', 'group'))
                assert r['model'] == model and r['condition'] == cond and r['finish_reason'] == 'stop'
                assert json.loads(r['expected']) == q['answer']
                for field, value in runner.grade(cond, q, r['output']).items():
                    if str(value) != r[field]:
                        raise ValueError(f'{model}/{cond}/{q["id"]}/{field}: {r[field]} != {value}')
                if cond != 'direct' or q['task'] == 'choice':
                    scores[q['id']] = int(r['correct'])
                checked += 1
        core[model] = scores
        totals[model] = [sum(scores.values()), len(scores)]
        assert totals[model] == summary['models'][model]['core']
    sensitivity = []
    for a, b, _ in analysis.COMPARISONS:
        deltas = Counter()
        for q in qlist:
            key = q['id']
            deltas[q['group']] += core[a][key] - core[b][key]
        sensitivity.append(cluster_sign_test(deltas.values()))
    return dict(run=run.name, regraded=checked, core=totals, cluster_sign_p=sensitivity,
                cluster_sign_holm=analysis.holm(sensitivity))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', type=Path, nargs='+')
    print(json.dumps([audit(path) for path in parser.parse_args().runs], indent=2))

