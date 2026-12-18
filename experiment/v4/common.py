import sys,hashlib,json,csv,time,os,random,subprocess,re,statistics,shutil
from pathlib import Path
from datetime import datetime
from collections import Counter,defaultdict
V=Path(__file__).resolve().parent
E=V.parent
ROOT=E.parent
H=E/'v2'
RESULT=E/'results'
OLD=[RESULT/'v2-20261120-215208',RESULT/'v3-20261120-223251']
R=RESULT/os.getenv('V4_RUN','v4-20261218-150936')
REPORT=ROOT/'期末繳交_v4補充'
sys.path[:0]=[str(H),str(E)]
import run_suite as v1,run_v2 as old,score_v2 as S,analyze_v2 as an,audit_results as au
M=an.MODELS[::-1]
seed=20261218
def sha(p):
 d=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8388608),b''): d.update(b)
 return d.hexdigest()
def js(x):return json.dumps(x,ensure_ascii=False,allow_nan=False)
def save(p,x):
 t=p.with_suffix(p.suffix+'.tmp')
 t.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
 t.replace(p)
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def lines(p):return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').split('\n') if x.strip()]
def dump(p,rows):p.write_text(''.join(js(x)+'\n' for x in rows),encoding='utf8')
def table(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
  w.writeheader()
  for r in rows:w.writerow({k:js(v) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def csvrows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def history():
 return {p.relative_to(ROOT).as_posix():sha(p) for d in [E,ROOT/'docs',ROOT/'期末繳交'] for p in d.rglob('*') if p.is_file() and V not in p.parents and 'v4-' not in str(p) and '__pycache__' not in str(p) and p.name!='suite.lock'}
def cmd(*args):return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)
def preflight():
 import platform,socket
 R.mkdir(exist_ok=True)
 if not (R/'history.json').exists():save(R/'history.json',history())
 with socket.socket() as s:s.bind(('127.0.0.1',8080))
 env=dict(start=v1.now(),python=sys.version,os=platform.platform(),free=shutil.disk_usage(ROOT).free,server_version=cmd(v1.SERVER,'--version'),server_settings=v1.SETTINGS,hardware=cmd('nvidia-smi','--query-gpu=name,driver_version,memory.total,clocks.max.sm,clocks.max.mem','--format=csv'),models={},port8080='free',guard=True,git=cmd('git','rev-parse','HEAD').strip(),github_HEAD_at_review='af48572acc603a039da98e4531cea61be033d1be',binaries={p.name:sha(p) for p in (v1.SERVER,old.BENCH)},temperature=0,stream=True,cache_prompt=False,reason_suffix=old.REASON_SUFFIX)
 (R/'baseline.txt').write_text(cmd('nvidia-smi'),encoding='utf8')
 for m,name in v1.MODELS:
  p=v1.find_model(name,False)
  ref=next(r for r in read(E/'model-integrity.json') if r['filename']==name)
  digest=sha(p)
  assert digest==ref['actual_sha256']==ref['expected_sha256'] and p.stat().st_size==ref['size_bytes'] and ref['revision']==p.parent.name
  assert read(OLD[1]/m/'command.json')==[str(v1.SERVER),'-m',str(p),'--alias',m]+v1.SETTINGS
  env['models'][m]=dict(ref,checked_v4=v1.now(),sha256=digest,mtime=p.stat().st_mtime_ns,bench_type=read(OLD[0]/m/'bench/bench.json')[0]['model_type'])
  print(m,digest,flush=True)
 save(R/'environment.json',env)
if __name__=='__main__':
 with v1.suite_guard():preflight()
