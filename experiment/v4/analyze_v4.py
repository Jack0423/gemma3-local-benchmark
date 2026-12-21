from rescore_v3 import *
import numpy as np
def loadrows(kind):
 return [read(p) for m in M for p in sorted((R/m/kind).glob('*.json'))]
def stats(rows):
 z=dict(n=len(rows),correct=sum(r['correct'] for r in rows),strict=sum(r['strict_correct'] for r in rows),format_errors=sum(1-r['format_correct'] for r in rows),truncated=sum(r['finish_reason']=='length' for r in rows))
 for f in ('missing','wrong_value','unanswered','multiple','explanation','raw_parse','tolerant_parse','root_object','schema_ok','field_acc','exact_strict','exact_tolerant','fenced'):
  a=[r[f] for r in rows if f in r]
  if a:z[f]=sum(a) if f!='field_acc' else float(np.mean(a))
 for f in ('output_tokens','total_ms','ttft_ms','generation_tps'):
  a=[float(r[f]) for r in rows if r.get(f) not in (None,'')]
  if a:z[f]=dict(n=len(a),mean=float(np.mean(a)),median=float(np.median(a)),p95=float(np.percentile(a,95)))
 for f in ('correct','strict','format_errors','truncated','missing'):
  if f in z:z[f+'_pct']=100*z[f]/len(rows)
 return z
def ci(d,strata):
 # paired resampling within fixed strata. Each new custom cluster is one independent prompt.
 rng=np.random.default_rng(seed);s=np.zeros(10000)
 for st in sorted(set(strata)):
  v=np.array([x for x,t in zip(d,strata) if t==st])
  s+=rng.choice(v,size=(10000,len(v))).sum(1)
 return np.percentile(100*s/len(d),[2.5,97.5]).tolist()
def compare(label,values,labels):
 pairs=[]
 for a,b,_ in an.COMPARISONS:
  x,y=values[a],values[b];u,v,p=an.mcnemar(x,y)
  ids=sorted(x);diff=[x[i]-y[i] for i in ids]
  both=sum(x[i]*y[i] for i in ids)
  lo,hi=ci(diff,[labels[i] for i in ids])
  pairs.append(dict(dataset=label,a=a,b=b,n=len(x),both=both,neither=len(x)-both-u-v,a_only=u,b_only=v,diff_pp=100*(u-v)/len(x),low=lo,high=hi,p=p))
 for row,p in zip(pairs,an.holm([x['p'] for x in pairs])):row['p_holm']=p
 return pairs
def telemetry(d,phase):
 rows=[r for p in d for r in csvrows(p)]
 def values(f,match):return [float(r[f]) for r in rows if r['phase']==match and r[f]!='']
 b=values('gpu_used_mib','baseline')
 z=dict(baseline=statistics.median(b) if b else None)
 for k in ['gpu_used_mib','gpu_util_pct','server_shared_mib','server_dedicated_mib']:
  a=values(k,phase);z[k]=dict(n=len(a),peak=max(a,default=None),mean=statistics.mean(a) if a else None)
 return z
def bench(d):
 z=telemetry([d/'gpu-memory.csv'],'bench')
 for r in read(d/'bench.json'):
  assert len(r['samples_ns'])==5
  key='pp512' if r['n_prompt']==512 else 'tg128'
  assert (r['n_prompt'],r['n_gen']) in [(512,0),(0,128)]
  v=[(r['n_prompt']+r['n_gen'])*1e9/t for t in r['samples_ns']]
  assert abs(statistics.mean(v)-r['avg_ts'])<.002 and abs(statistics.stdev(v)-r['stddev_ts'])<.002
  z[key]=[r['avg_ts'],r['stddev_ts']]
 assert 'tg128' in z and 'pp512' in z
 return z
def analyze(write=True):
 rows=loadrows('formal');repeats=loadrows('repeat')
 assert len(rows)==1080 and len(repeats)==60
 hist,_=correct_historical()
 controls=hist+[x for x in rows if x['condition'] in 'BC']
 summaries={};pairs=[];effects=[]
 for m in M:
  z=[x for x in rows if x['model']==m]
  assert len(z)==360
  if write:table(R/m/'formal.csv',z)
  s=summaries[m]={}
  for k in ('custom','tmmlu'):
   data=[r for r in z if r['dataset']==k]
   group='task' if k=='custom' else 'group_id'
   s[k]=stats(data)
   s[k+'_by']={t:stats([x for x in data if x[group]==t]) for t in sorted({x[group] for x in data})}
  s['controls']={k:stats([x for x in controls if x['condition']==k and x['model']==m]) for k in 'ABCD'}
  s['bench_v2']=bench(OLD[0]/m/'bench')
  if (R/m/'bench'/'bench.json').exists():s['bench_v4']=bench(R/m/'bench')
  s['gpu']=telemetry((R/m).glob('run-*/gpu-memory.csv'),'formal')
  s['repro']={}
  for k in 'AD':
   rep=[r for r in repeats if r['model']==m and r['condition']==k]
   s['repro'][k]={f:sum(x[f] for x in rep) for f in ['same_text','same_final','same_strict','same_numeric']}
  for score in ('correct','strict_correct'):
   vals={k:{x['question_id']:x[score] for x in controls if x['model']==m and x['condition']==k} for k in 'ABCD'}
   for name,f in [('C-A',lambda a,b,c,d:c-a),('D-B',lambda a,b,c,d:d-b),('B-A',lambda a,b,c,d:b-a),('D-C',lambda a,b,c,d:d-c),('D-B-C+A',lambda a,b,c,d:d-b-c+a)]:
    delta=[f(*(vals[k][i] for k in 'ABCD')) for i in sorted(vals['A'])]
    lo,hi=ci(delta,[0]*100)
    e=dict(model=m,score=score,effect=name,diff_pp=sum(delta),low=lo,high=hi,counts=dict(Counter(map(str,delta))))
    if len(name)==3:
     a,b=map(vals.get,name.split('-'));u,v,p=an.mcnemar(a,b)
     both=sum(a[k]*b[k] for k in a)
     e.update(p=p,both=both,neither=100-u-v-both,a_only=u,b_only=v)
    effects.append(e)
 for score in ('correct','strict_correct'):
  fam=[x for x in effects if x['score']==score and 'p' in x]
  for x,p in zip(fam,an.holm([x['p'] for x in fam])):x['p_holm']=p
 for k in ['custom','tmmlu','A','B','C','D']:
  z=[x for x in (controls if len(k)==1 else rows) if x['condition']==k]
  labels={x['question_id']:x['group_id'] if k=='tmmlu' else x['task'] for x in z}
  pairs+=compare(k,{m:{x['question_id']:x['correct'] for x in z if x['model']==m} for m in M},labels)
 for row,p in zip(pairs[:6],an.holm([x['p'] for x in pairs[:6]])):row['holm6']=p
 h=read(R/'rescore.json')
 all9=h['strict']['pairs']+pairs[:6]
 for row,p in zip(all9,an.holm([x['p'] for x in all9])):row['holm9']=p
 result=dict(pairs=pairs,effects=effects,history=h)
 if write:
  save(R/'summary_v4.json',summaries);save(R/'statistical_analysis.json',result)
  table(R/'control.csv',controls);table(R/'repeat.csv',repeats);table(R/'effects.csv',effects);table(R/'paired.csv',all9+h['numeric']['pairs']+pairs[6:])
  table(R/'errors.csv',[dict(r,category='長度上限' if r['finish_reason']=='length' else '格式或缺答' if not r['format_correct'] else '內容') for r in rows if not r['correct'] or not r['strict_correct']])
 return summaries,result
if __name__=='__main__':analyze()
