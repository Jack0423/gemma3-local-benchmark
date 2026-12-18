from inference import *
import answer_validation as av,sample_tmmlu as tm
def design():
 custom=lines(V/'questions_custom_v4.jsonl')
 external=lines(V/'questions_tmmlu_v4.jsonl')
 hist=[q for q in lines(H/'questions_v3.jsonl') if q['task']=='math']
 tasks=[dict(q,condition='custom',dataset='custom',source='Codex',system=old.JSON_SYSTEM if q['task']=='json' else None,limit={'math':1024,'json':512}.get(q['task'],128)) for q in custom]
 tasks+=[dict(q,condition='tmmlu',dataset='tmmlu',limit=128) for q in external]
 for k in 'BCAD':
  c='direct' if k in 'AB' else 'math_reason'
  tasks.extend(dict(q,prompt=old.CONDITIONS[c][3](q),condition=k,dataset='v3_math',source='questions_v3.jsonl',limit=1024 if k in 'BD' else 128) for q in hist)
 rng=random.Random(seed)
 checks=[q for k in 'AD' for q in rng.sample([x for x in tasks if x['condition']==k],10)]
 formal=tasks[:360];random.Random(seed).shuffle(formal)
 return tasks,formal,checks
def key(q):return q['condition']+'_'+q['id']
def validate():
 test()
 tasks,formal,checks=design()
 assert len({key(q) for q in tasks})==len(tasks)==560 and len(checks)==20
 assert Counter(q['condition'] for q in formal)==dict(B=100,C=100,custom=60,tmmlu=100)
 bank=av.bank();assert bank==lines(V/'questions_custom_v4.jsonl')
 assert Counter(q['task'] for q in bank)==dict(math=20,logic=15,reading=15,json=10)
 assert tm.sample()==(lines(V/'questions_tmmlu_v4.jsonl'),lines(R/'excluded.jsonl'))
 assert len({x['id'] for x in tasks[:160]+lines(H/'questions_v3.jsonl')})==390
 assert len({js(q['schema']) for q in bank if 'schema' in q})==10
 lens=[];near=[]
 def grams(s):
  t=re.sub(r'\W','',s);return {t[i:i+4] for i in range(len(t)-3)}
 oldq={q['id']:grams(q.get('question',q['prompt'])) for p in [E/'formal.jsonl',H/'questions_v2.jsonl',H/'questions_v3.jsonl'] for q in lines(p)}
 for q in bank:
  g=grams(q['question'])
  j,k=max((len(g&v)/len(g|v),k) for k,v in oldq.items())
  assert j<.5
  near.append([q['id'],k,j]);oldq[q['id']]=g
  if 'passage' in q:
   n=len(re.findall('[一-鿿]',q['passage']));assert 350<=n<=650;lens.append(n)
  if 'options' in q:assert len(set(q['options']))==4 and q['answer'] in 'ABCD'
  if 'schema' in q:
   d=grade(q,js(q['answer']),'custom');assert d['schema_ok'] and d['correct'] and d['field_acc']==1
 assert len({q['prompt'] for q in tasks[:160]})==160
 assert all(a['prompt']==b['prompt'] for a,b in zip(tasks[160:360],tasks[360:]))
 assert read(OLD[1]/'environment.json')['reason_suffix']==old.REASON_SUFFIX
 return dict(validated=160,choice=Counter(q['answer'] for q in bank if 'options' in q),chars=lens,nearest=near,formal=[key(q) for q in formal],repeat=[key(q) for q in checks])
def precheck(m):
 with server(m,'precheck') as (folder,mon):
  z=tokens(smoke);r=generate(m,smoke)
  g=grade(smoke,r['raw_output'],'smoke')
  save(folder/'smoke.json',dict(model=m,question=smoke,tokenizer=z,response=r,grade=g))
  assert z['n']==r['input_tokens'] and r['finish_reason']=='stop' and g['correct']
  data={};cache={}
  for q in design()[0]:
   msg=js(messages(q))
   if msg not in cache:cache[msg]=tokens(q)
   t=cache[msg]
   assert q['prompt'] in t['template'] and (not q.get('system') or q['system'] in t['template'])
   assert t['n']+q['limit']<=2048,(key(q),t['n'])
   data[key(q)]=dict(**t,limit=q['limit'],remaining=2048-t['n']-q['limit'])
  save(R/m/'tokens.json',data)
  print(m,len(data),min(x['remaining'] for x in data.values()),flush=True)
if __name__=='__main__':
 with v1.suite_guard():
  save(R/'validation1.json',validate())
  for m in M:precheck(m)
  save(R/'validation2.json',validate())
