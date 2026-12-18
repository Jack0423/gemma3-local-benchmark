from common import *
from decimal import Decimal
RELAX=re.compile(S.FINAL.pattern.replace('(?P<number>',r'(?:答案\s*)?(?P<number>'),re.I)
def check_json(x,s,a,path='$'):
 if isinstance(s,dict) and isinstance(x,dict):
  err=[path+'.'+k+':extra' for k in sorted(x.keys()-s.keys())]
  for k,t in s.items():
   loc=path+'.'+k
   if k not in x:err.append(loc+':missing')
   else:err+=check_json(x[k],t,(a or {}).get(k),loc)
  return err
 if isinstance(s,list) and isinstance(x,list):
  err=[];a=a or []
  if len(a)!=len(x):err.append(path+':length')
  for i,v in enumerate(x):err+=check_json(v,s[0],a[i] if i<len(a) else None,path+f'[{i}]')
  return err
 if not isinstance(s,str) or not S.type_ok(x,s):return [path+':type']
 return [] if S.value_equal(x,a) else [path+':value']
def grade(q,out,cond):
 t=q['task'];a=q['answer'];x=out.strip()
 d=dict(unanswered=int(not x))
 if t=='math':
  last=x.splitlines()[-1] if x else ''
  if cond in ('A','B'):
   fmt=bool(re.fullmatch(S.NUMBER,x));v=x if fmt else None
   strict=S.grade_math_direct(out,a)
  else:
   strict,fmt=S.grade_math_reason(out,a)
   m=RELAX.fullmatch(last);v=m['number'] if m else None
   if cond=='custom':
    fmt=bool(re.fullmatch(r'FINAL: -?[0-9]+(?:\.[0-9]+)?',last))
    strict=int(fmt and S.num_equal(v,a))
  content=int(v is not None and S.num_equal(v,a))
  d.update(final=v,missing=int(v is None),wrong_value=int(v is not None and not content))
  correct=content
 elif t=='json':
  parsed=None;raw=tol=fenced=0;issues=[]
  try:parsed=S.parse_strict(x);raw=tol=1
  except ValueError as e:
   m=S.FENCE.fullmatch(x)
   if m:
    fenced=1
    try:parsed=S.parse_strict(m[1]);tol=1
    except ValueError as e2:issues=[str(e2)]
   else:issues=[str(e)]
  root=isinstance(parsed,dict)
  if tol:issues=check_json(parsed,q['schema'],a)
  schema=root and all(e.endswith((':value',':length')) for e in issues)
  field=sum(k in parsed and S.value_equal(parsed[k],v) for k,v in a.items())/len(a) if root else 0
  content=int(root and S.value_equal(parsed,a));correct=strict=raw*content;fmt=raw and schema
  d.update(raw_parse=raw,tolerant_parse=tol,root_object=int(root),schema_ok=int(schema),field_acc=field,exact_strict=strict,exact_tolerant=content,fenced=fenced,issues=issues)
 else:
  fmt=x in list('ABCD');strict=content=correct=int(x==a)
  d.update(multiple=int(len(set(re.findall(r'[A-D]',x)))>1),explanation=int(bool(re.sub(r'[ABCD\s,，。.:：、()（）*]','',x))))
 return dict(correct=correct,strict_correct=strict,format_correct=int(fmt),content_correct=content,**d)
def test():
 q=dict(task='math',answer='15')
 for x,vals in [('15',(1,1,1)),('答案 15',(0,1,0)),('15.0',(1,1,1)),('16',(0,0,1)),('15 或 16',(0,0,0)),('15\n結束',(0,0,0)),('15.00000000000001',(0,0,1))]:
  d=grade(q,'15\nFINAL: '+x,'D');assert (d['strict_correct'],d['correct'],d['format_correct'])==vals
 assert not grade(q,'15\nFINAL:','C')['correct']
 assert grade(q,'**FINAL：答案15**','D')['correct']
 assert not grade(q,'15','custom')['correct']
 for x in ('a','AB','A 因為',''):assert not grade(dict(task='logic',answer='A'),x,'custom')['correct']
 q=dict(task='json',answer={'a':[True,None],'b':1},schema={'a':['boolean|null'],'b':'integer'})
 for x in ['{"a":[1,null],"b":1}','{"a":[true,null],"b":true}','{"a":[true,null],"b":1,"b":1}','{"b":NaN}','{"a":[true,null],"b":1,"c":0}','{}','null','[]']:
  assert not grade(q,x,'custom')['correct']
 good='{"b":1.0, "a":[true,null]}'
 assert grade(q,good,'custom')['correct']
 d=grade(q,'~~~'.replace('~',chr(96))+'\n'+good+'\n'+chr(96)*3,'custom')
 assert d['content_correct'] and not d['correct']
if __name__=='__main__':test();print('PASS')

