from validate_questions import *
from rescore_v3 import correct_historical
import traceback
def verify_freeze():
 man=read(V/'frozen_manifest.json')
 assert man==read(R/'manifest.json')
 for name,h in man['files'].items():
  if sha(ROOT/name)!=h:raise RuntimeError('Frozen file changed: '+name)
 return man
def fail(**kwargs):append(R/'exceptions.jsonl',dict(timestamp=v1.now(),trace=traceback.format_exc(),**kwargs))
def meta(m,q):
 return dict(run_id=R.name,model=m,model_sha256=read(R/'environment.json')['models'][m]['sha256'],dataset=q['dataset'],source=q['source'],task=q['task'],condition=q['condition'],question_id=q['id'],group_id=q['group'],prompt=q['prompt'],system_prompt=q.get('system'),expected_answer=q['answer'],max_tokens=q['limit'])
def repro(row,h):
 def parsed(r):return Decimal(r['final']) if r['final'] is not None else None
 return dict(same_text=row['raw_output']==h['raw_output'],same_final=parsed(row)==parsed(h),same_strict=row['strict_correct']==h['strict_correct'],same_numeric=row['correct']==h['correct'],both_missing=row['final'] is None and h['final'] is None)
def run_model(m):
 tasks,formal,checks=design()
 todo=[(kind,q,R/m/kind/(key(q)+'.json')) for kind,lst in [('repeat',checks),('formal',formal)] for q in lst]
 for kind in ('repeat','formal'):(R/m/kind).mkdir(exist_ok=True)
 for _,_,p in todo:
  if p.exists() and p.with_suffix('.raw').exists():
   assert read(p)['raw_output']==read(p.with_suffix('.raw'))['raw_output']
   p.with_suffix('.raw').unlink()
 todo=[x for x in todo if not x[2].exists()]
 if not todo:return
 hist={(x['condition'],x['question_id']):x for x in correct_historical()[0] if x['model']==m}
 tok=read(R/m/'tokens.json')
 started=time.monotonic()
 with server(m,'run') as (folder,mon):
  warm=generate(m,smoke);save(folder/'warmup.json',warm)
  assert warm['finish_reason']=='stop' and warm['input_tokens']==tokens(smoke)['n']
  for i,(kind,q,p) in enumerate(todo,1):
   mon.phase=kind;uid=key(q)
   pending=p.with_suffix('.raw')
   failures=R/m/kind/(uid+'.failures.jsonl')
   retries=len(lines(failures)) if failures.exists() else 0
   if not pending.exists():
    for attempt in range(3):
     try:
      response=generate(m,q)
     except Exception as exc:
      append(failures,dict(utc=v1.now(),error=repr(exc)));fail(model=m,uid=uid,kind=kind)
      retries+=1
      if attempt==2:raise
      time.sleep(3);continue
     save(pending,dict(**meta(m,q),**response,timestamp=v1.now(),retry_count=retries,error=None,session=folder.name))
     break
   r=read(pending)
   assert r['finish_reason'] in ('stop','length') and r['input_tokens']==tok[uid]['n'] and 0<=r['output_tokens']<=q['limit'],(uid,r.get('input_tokens'),tok[uid]['n'])
   r.update(grade(q,r['raw_output'],q['condition']))
   if kind=='repeat':r.update(repro(r,hist[q['condition'],q['id']]))
   save(p,r)
   pending.unlink()
   nf=sum(1 for path in R.glob('*/formal/*.json'))
   nr=sum(1 for path in R.glob('*/repeat/*.json'))
   status('running',model=m,uid=uid,formal=nf,repeat=nr,model_done=380-len(todo)+i,eta_seconds=round((time.monotonic()-started)/i*(1140-nf-nr)))
 z=[read(p) for p in sorted((R/m/'formal').glob('*.json'))];assert len(z)==360
 table(R/m/'formal.csv',z)
 append(R/'milestones.jsonl',dict(model=m,formal=len(z),time=v1.now()))
 print('MODEL_DONE',m,flush=True)
def main():
 assert __debug__
 verify_freeze();test()
 assert history()==read(R/'history.json')
 for p in [v1.SERVER,old.BENCH]:assert sha(p)==read(R/'environment.json')['binaries'][p.name]
 env=read(R/'environment.json')
 assert cmd(v1.SERVER,'--version')==env['server_version']
 assert cmd('nvidia-smi','--query-gpu=name,driver_version,memory.total,clocks.max.sm,clocks.max.mem','--format=csv')==env['hardware']
 if not (R/'start.json').exists():save(R/'start.json',dict(utc=v1.now()))
 append(R/'sessions.jsonl',dict(time=v1.now(),pid=os.getpid()))
 for m in M:
  for attempt in range(3):
   try:run_model(m);break
   except Exception:
    fail(model=m,stage='run')
    if attempt==2:raise
    time.sleep(15)
 assert sum(1 for p in R.glob('*/formal/*.json'))==1080
 if not (R/'inference_end.json').exists():save(R/'inference_end.json',dict(utc=v1.now()))
 for m in M:
  dest=R/m/'bench'
  if not dest.exists():
   try:
    idle();status('bench',model=m,formal=1080,repeat=60)
    old.bench(m,v1.find_model(dict(v1.MODELS)[m],False),dest)
    from analyze_v4 import bench
    bench(dest)
   except Exception:
    fail(model=m,stage='optional bench')
    if dest.exists():dest.rename(dest.with_name('failed-bench-'+str(time.time_ns())))
 from audit_v4 import finish
 finish()
if __name__=='__main__':
 with v1.suite_guard():
  try:main()
  except Exception:
   fail(stage='stop');status('stopped',error=traceback.format_exc());raise

