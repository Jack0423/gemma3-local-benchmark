"""Re-score v1 raw JSON outputs with the v2 layered rules. Reads v1 CSVs only; writes next to this script."""
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_v2 as S  # noqa: E402

run = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'results' / '20261120-205032'
q = {r['id']: r for r in map(json.loads, (HERE / 'questions_v2.jsonl').read_text(encoding='utf-8').splitlines())}
out = {}
for m in ('12b-q4', '12b-q8', '27b-iq3'):
    with (run / m / 'formal.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['task'] == 'json']
    tot = {}
    for r in rows:
        for k, v in S.grade_json(r['output'], q[r['id']]['answer'], q[r['id']]['schema']).items():
            tot[k] = tot.get(k, 0) + v
    tot['field_acc'] = round(tot['field_acc'] / len(rows), 4)
    out[m] = tot
    print(m, tot)
(HERE / 'v1_json_rescored.json').write_text(json.dumps(dict(source=str(run), n=50, layers=out), ensure_ascii=False, indent=2), encoding='utf-8')
