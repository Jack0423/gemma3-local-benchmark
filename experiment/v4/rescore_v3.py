from score_v4 import *
def correct_historical():
 rows=[];core={}
 for m in M:
  core[m]={}
  for c in old.CONDITIONS:
   for x in an.load(OLD[1],m,c):
    if x['task']=='math':
     k='A' if c=='direct' else 'D'
     g=grade(dict(task='math',answer=json.loads(x['expected'])),x['output'],k)
     assert g['strict_correct']==int(x['correct'])
     rows.append(dict(model=m,condition=k,question_id=x['id'],group_id=x['group'],task='math',raw_output=x['output'],expected_answer=json.loads(x['expected']),max_tokens=128 if k=='A' else 1024,**{f:x[f] for f in ('output_tokens','ttft_ms','total_ms','finish_reason','generation_tps')},**g))
    if c!='direct' or x['task']=='choice':
     s=int(x['correct']);core[m][x['id']]=[s,g['correct'] if x['task']=='math' else s]
 return rows,core
def verify():
 import contextlib,io
 evidence={}
 for d in OLD:
  ver=d.name[:2];env=read(d/'environment.json')
  dest=R/'rebuilt'/ver
  with contextlib.redirect_stdout(io.StringIO()):an.main(d,dest)
  x=read(dest/f'summary_{ver}.json');y=read(d/f'summary_{ver}.json')
  diff=[k for k in x.keys()|y.keys() if x.get(k)!=y.get(k)]
  assert not set(diff)-{'run'},diff
  logs={}
  for m in M:
   log=(d/m/'server.log').read_text(encoding='utf8',errors='replace')
   gpu=csvrows(d/m/'gpu-memory.csv')
   logs[m]=dict(offload=re.findall('offloaded (.*) layers',log),peak=max(int(a['gpu_used_mib']) for a in gpu),command=read(d/m/'command.json'))
  evidence[ver]=dict(rebuilt_differences=diff,archive_hash_match={f:sha(H/f)==h for f,h in env['sha256'].items()},audit=au.audit(d),logs=logs)
 save(R/'history_checks.json',evidence)
def rescore():
 rows,core=correct_historical()
 table(R/'historical_math.csv',rows)
 group={q['id']:q['group'] for q in lines(H/'questions_v3.jsonl')}
 out={}
 for i,k in enumerate(['strict','numeric']):
  scores={m:{q:t[i] for q,t in core[m].items()} for m in M}
  stats=[]
  for a,b,_ in an.COMPARISONS:
   l,r=scores[a],scores[b]
   u,v,p=an.mcnemar(l,r)
   lo,hi,n=an.cluster_ci(l,r,group)
   d=Counter()
   for q in group:d[group[q]]+=l[q]-r[q]
   both=sum(l[q]*r[q] for q in l)
   stats.append(dict(dataset=k,a=a,b=b,n=len(l),both=both,neither=len(l)-both-u-v,a_only=u,b_only=v,diff_pp=(u-v)*100/len(l),low=lo*100,high=hi*100,clusters=n,p=p,sign=au.cluster_sign_test(d.values())))
  for f in ['p','sign']:
   for s,p in zip(stats,an.holm([s[f] for s in stats])):s[f+'_holm']=p
  out[k]=dict(totals={m:sum(v.values()) for m,v in scores.items()},pairs=stats)
 out['math']=[]
 for m in M:
  for c in 'AD':
   z=[r for r in rows if r['condition']==c and r['model']==m]
   out['math'].append(dict(model=m,condition=c,**{f:sum(r[f] for r in z) for f in ['strict_correct','content_correct','format_correct','missing','wrong_value']},truncated=sum(r['finish_reason']=='length' for r in z),format_errors=sum(1-r['format_correct'] for r in z),changed=[r['question_id'] for r in z if r['strict_correct']!=r['correct']]))
 save(R/'rescore.json',out)
 print(js(out))
if __name__=='__main__':test();verify();rescore()
