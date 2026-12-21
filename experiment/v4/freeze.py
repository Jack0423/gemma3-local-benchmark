from audit_v4 import *
with v1.suite_guard():
 assert __debug__ and not (V/'frozen_manifest.json').exists()
 assert not list(R.glob('*/formal/*.json')) and not list(R.glob('*/repeat/*.json'))
 checks=validate()
 assert checks==read(R/'validation1.json')==read(R/'validation2.json')
 if not (R/'exceptions.jsonl').exists():(R/'exceptions.jsonl').touch()
 paths=[p for p in V.iterdir() if p.is_file()]+[H/f for f in ['questions_v2.jsonl','questions_v3.jsonl','score_v2.py','run_v2.py','audit_results.py','analyze_v2.py']]+[E/'run_suite.py',E/'model-integrity.json',R/'environment.json',R/'validation1.json',R/'validation2.json',R/'history.json',R/'sampling.json',R/'excluded.jsonl',ROOT/'Run-V4-Tests.cmd',ROOT/'Analyze-V4-Results.cmd']
 for m in M:
  data=read(R/m/'tokens.json')
  assert len(data)==560 and min(v['remaining'] for v in data.values())>=0
  assert any(read(p)['grade']['correct'] for p in (R/m).glob('precheck-*/smoke.json'))
  paths.append(R/m/'tokens.json')
  print(m,bench(OLD[0]/m/'bench')['pp512'])
 assert history()==read(R/'history.json')
 manifest=dict(version='v4.0',time=v1.now(),files={p.relative_to(ROOT).as_posix():sha(p) for p in paths})
 save(V/'frozen_manifest.json',manifest);save(R/'manifest.json',manifest);verify_freeze()
 print('FROZEN',len(paths),sha(R/'manifest.json'))
