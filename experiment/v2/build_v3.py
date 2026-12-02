"""Build questions_v3.jsonl = questions_v2.jsonl with only the ambiguous template-10 wording fixed.

Written AFTER seeing v2 results (see PLAN_v3.md). Answers, schemas and all other 225 items are unchanged.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE / 'questions_v2.jsonl'
V2_SHA = 'b277c9d12e2506c23427bdee6b2032f0e75b193dc7c08ddb22c905712a740e16'
OLD = 'message 保留引號內的文字與標點。'
NEW = 'message 只放引號內的文字，不含「」引號本身；引號內的標點要保留。'

assert hashlib.sha256(V2.read_bytes()).hexdigest() == V2_SHA, 'questions_v2.jsonl changed'
rows, changed = [], 0
for line in V2.read_text(encoding='utf-8').splitlines():
    r = json.loads(line)
    if r['group'] == 'template-10':
        assert r['prompt'].count(OLD) == 1
        r['prompt'] = r['prompt'].replace(OLD, NEW)
        changed += 1
    rows.append(r)
assert changed == 5 and len(rows) == 230
out = HERE / 'questions_v3.jsonl'
out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
print('changed', changed, 'SHA256', hashlib.sha256(out.read_bytes()).hexdigest())
