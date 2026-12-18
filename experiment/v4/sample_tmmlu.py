from common import *
REV='639a64db464b4661feb91817b9edfe43932bdf18'
SUB='tve_mathematics logic_reasoning computer_science junior_science_exam secondary_physics junior_chemistry tve_natural_sciences geography_of_taiwan junior_social_studies economics'.split()
PREFIX='請閱讀以下題目，從 A、B、C、D 中選出唯一最適合的答案。\n只輸出一個大寫英文字母，不要提供解釋。\n\n'
def sample():
 import requests
 rng=random.Random(seed)
 dest=R/'tmmlu_source'
 dest.mkdir(exist_ok=True)
 out=[]; excluded=[]; seen=set()
 for s in SUB:
  name=s+'_test.csv'
  url=f'https://huggingface.co/datasets/ikala/tmmluplus/resolve/{REV}/data/{name}'
  p=dest/name
  if not p.exists():
   r=requests.get(url,timeout=60);r.raise_for_status()
   assert b'question' in r.content[:100]
   p.write_bytes(r.content)
  filehash=sha(p)
  rows=csvrows(p);idx=list(range(len(rows)));rng.shuffle(idx)
  count=0
  for i in idx:
   row=rows[i];q=row['question'];opts=[row[k] for k in 'ABCD']
   key=re.sub(r'\s','',q)
   content=q+'\n'+'\n'.join(k+'. '+row[k] for k in 'ABCD')
   reason=''
   if row['answer'] not in list('ABCD') or not key:reason='缺題幹或答案'
   elif len({o.strip() for o in opts if o.strip()})!=4 or '�' in content:reason='缺漏、重複或損壞選項'
   elif re.search('附圖|如下圖|上圖|右圖|左圖|下圖|圖中|圖示如下|如圖|圖[一二三四1-9]|下表|附表|見表|上表|如右|如左|下列何圖|選項圖',content):reason='依賴未附圖表'
   elif re.search('[①-⑩] +[0-9]{3}$',row['C']):reason='選項夾入頁碼且題幹缺反應式'
   elif key in seen:reason='重複題幹'
   if reason:
    excluded.append(dict(subset=s,index=i,reason=reason,row=row));continue
   seen.add(key);count+=1
   out.append(dict(id=f'T-{s}-{i}',task='tmmlu',group=s,prompt=PREFIX+content,answer=row['answer'],source='ikala/tmmluplus',revision=REV,url=url,license='MIT',subset=s,split='test',index=i,row=row,question_sha256=hashlib.sha256(q.encode()).hexdigest(),row_sha256=hashlib.sha256(js(row).encode()).hexdigest(),csv_sha256=filehash,seed=seed,sampler='1.1'))
   if count==10:break
  assert count==10
  print(s,len(rows),flush=True)
 return out,excluded
if __name__=='__main__':
 out,exc=sample()
 p=V/'questions_tmmlu_v4.jsonl'
 if (V/'frozen_manifest.json').exists():assert lines(p)==out
 else:
  dump(p,out);dump(R/'excluded.jsonl',exc)
  save(R/'sampling.json',dict(utc=v1.now(),version='1.1',revision=REV,seed=seed,counts=Counter(q['group'] for q in out),excluded=len(exc),sampler_sha256=sha(Path(__file__))))

