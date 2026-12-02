"""Read-only audit of original questions, scoring, telemetry and repeatability."""
from collections import Counter
import csv
from datetime import datetime
from decimal import Decimal
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys
from zipfile import ZipFile

BASE=Path(r'F:\LocalLLM\experiment')
OUT=Path(r'C:\Users\jack9\Documents\Codex\2026-11-20\files-mentioned-by-the-user-windows\outputs')
sys.path.insert(0,str(BASE))
import evaluate

questions=evaluate.load_questions(BASE/'formal.jsonl')
by_id={q['id']:q for q in questions}
labels=('12b-q4','12b-q8','27b-iq3')
runs=('20261120-201416','20261120-205032')
rows_by_run={}
audit={'question_count':len(questions),'file_checks':[],'score_mismatches':[],
       'summary_mismatches':[],'row_validation_errors':[],'models':{},'ground_truth':{},'archived_response_checks':[]}
with ZipFile(OUT/'Gemma3-experiment-results.zip') as archive:
    manifest_name=next(name for name in archive.namelist() if name.endswith('/SHA256.json'))
    frozen_manifest={key.replace('\\','/'):value for key,value in json.loads(archive.read(manifest_name)).items()}
for run in runs:
    directory=BASE/'results'/run
    environment=json.loads((directory/'environment.json').read_text(encoding='utf-8'))
    summaries={r['model']:r for r in json.loads((directory/'summary.json').read_text(encoding='utf-8'))}
    rows_by_run[run]={}
    for name in ('pilot','formal'):
        digest=hashlib.sha256((BASE/f'{name}.jsonl').read_bytes()).hexdigest()
        audit['file_checks'].append(dict(run=run,file=name,sha256=digest,matches=digest==environment['question_sha256'][name]))
    for label in labels:
        rows_by_run[run][label]={}
        for name in ('pilot','formal'):
            response_path=directory/label/f'{name}.csv'
            digest=hashlib.sha256(response_path.read_bytes()).hexdigest()
            archive_key=f'experiment/results/{run}/{label}/{name}.csv'
            audit['archived_response_checks'].append(dict(run=run,model=label,suite=name,matches=digest==frozen_manifest[archive_key]))
            qmap={q['id']:q for q in evaluate.load_questions(BASE/f'{name}.jsonl')}
            with (directory/label/f'{name}.csv').open(encoding='utf-8-sig',newline='') as file:
                rows=list(csv.DictReader(file))
            if len(rows)!=len(qmap) or len({r['id'] for r in rows})!=len(rows) or {r['id'] for r in rows}!=set(qmap):
                audit['row_validation_errors'].append([run,label,name,'IDs/count'])
            rows_by_run[run][label][name]={r['id']:r for r in rows}
            for row in rows:
                question=qmap[row['id']]
                correct,valid=evaluate.grade(question['task'],row['output'],question['answer'])
                if row['model']!=label or row['task']!=question['task'] or row['expected']!=evaluate.canonical_json(question['answer']):
                    audit['row_validation_errors'].append([run,label,name,row['id'],'metadata'])
                if int(row['correct'])!=int(correct) or row['json_valid']!=str(valid):
                    audit['score_mismatches'].append([run,label,name,row['id']])
                if float(row['total_ms'])<float(row['ttft_ms']) or float(row['ttft_ms'])<0 or int(row['output_tokens'])<0:
                    audit['row_validation_errors'].append([run,label,name,row['id'],'timing'])
            summary=summaries[label][name]
            computed={'n':len(rows),'correct':sum(int(r['correct']) for r in rows),'truncated':sum(r['finish_reason']=='length' for r in rows)}
            for task in ('math','choice','json'):
                group=[r for r in rows if r['task']==task]
                computed[task+'_n']=len(group)
                computed[task+'_correct']=sum(int(r['correct']) for r in group)
            computed['json_valid']=sum(int(r['json_valid']) for r in rows if r['task']=='json')
            for field in ('ttft_ms','total_ms','generation_tps','output_tokens'):
                values=[float(r[field]) for r in rows if r[field]!='']
                computed['median_'+field]=median(values) if values else None
            for field,value in computed.items():
                if value!=summary[field]:
                    audit['summary_mismatches'].append([run,label,name,field,value,summary[field]])

# Re-derive all 50 math keys using exact arithmetic rather than copying the key list.
calculations=[
 ('38*27',38*27),('936/24',F(936,24)),('125*16-375',125*16-375),('(84-36)/6+19',F(84-36,6)+19),
 ('2.75+3.6-1.85',F('2.75')+F('3.6')-F('1.85')),('0.48*25',F('.48')*25),('3/4+5/8',F(3,4)+F(5,8)),
 ('18*7+9',18*7+9),('1680*0.75',1680*F('.75')),('2400*0.85-160',2400*F('.85')-160),
 ('860*1.05',860*F('1.05')),('15000*0.02*3',15000*F('.02')*3),('(720-600)/600*100',F(720-600,600)*100),
 ('(290-250)/250*100',F(290-250,250)*100),('72*35/60',F(72*35,60)),('4.5/(30/60)',F('4.5')/F(30,60)),
 ('12/(5-3)',F(12,5-3)),('180/(40+50)',F(180,40+50)),('1/(1/6+1/12)',1/(F(1,6)+F(1,12))),
 ('(18-6)*15',(18-6)*15),('(9+6)*8+9*4',(9+6)*8+9*4),('66*7/(4+7)',F(66*7,4+7)),
 ('140/(5-3)*(5+3)',F(140,5-3)*(5+3)),('200*0.15/300*100',200*F('.15')/300*100),
 ('100*0.10+300*0.20',100*F('.10')+300*F('.20')),('16*(54/2-16)',16*(F(54,2)-16)),
 ('18*7/2',F(18*7,2)),('3.14*5*5',F('3.14')*25),('12*5*4',12*5*4),('7*50000/100000',F(7*50000,100000)),
 ('82*5-321',82*5-321),('27+5',27+5),('10*(2*4+9*3)/2',F(10*(2*4+9*3),2)),('(52-7)/3',F(52-7,3)),
 ('(18+20)/(5-3)',F(18+20,5-3)),('(44-2*16)/2',F(44-2*16,2)),('(920-9*80)/(120-80)',F(920-9*80,120-80)),
 ('40-(24+28-17)',40-(24+28-17)),('3/(5+3)',F(3,5+3)),('2/6*300',F(2,6)*300),
 ('264*(1-1/3)*(1-1/4)',264*(1-F(1,3))*(1-F(1,4))),('95%8',95%8),('ceil(65/7)',(65+6)//7),
 ('(8*60+5+5*12)%60',(8*60+5+5*12)%60),('(16*60+20)-(13*60+45)',(16*60+20)-(13*60+45)),
 ('500-3*85-2*28',500-3*85-2*28),('(47+9)/2',F(47+9,2)),('36-2*12',36-2*12),('(94+18)/4',F(94+18,4)),
 ('500*1.1*1.1',500*F('1.1')**2),
]
math_checks=[]
for i,(expression,value) in enumerate(calculations,1):
    question=by_id[f'FM{i:02}']
    math_checks.append(dict(id=question['id'],derivation=expression,derived=str(Decimal(F(value).numerator)/Decimal(F(value).denominator)),expected=question['answer'],matches=F(value)==F(question['answer'])))
audit['ground_truth']['math']=math_checks

# Independently reviewed answer meanings; verify their randomized A/B/C/D mapping.
choice_meanings=['上午八點','週一','六月十九日','二樓會議室','素食便當','等待店家確認','免費','有成人陪同','抽屜裡','藍色',
 '六十元','一百二十元冷凍費','行銷組','行銷組結束後','出發日期','校門口','不能，因為有人預約','十四天','無糖','二十元','市民廣場站','照常停靠',
 '甲隊','淨勝球','電子郵件','週四中午十二點','盤點','週三','三公里','禁止進入','已經超過','十四點','每日照光時間','一週後高度',
 '運動與睡眠有相關','未排除工作型態差異','產品 A','網路連線','尚未錄取，仍在候補','登記先後','草莓','預約','配送站','明天下午','三百元','首次申辦者','阿哲','小芳','五十元','以一小時計']
choice_checks=[]
for i,meaning in enumerate(choice_meanings,1):
    q=by_id[f'FR{i:02}']
    options=dict(re.findall(r'(?:^|\s)([ABCD])\. (.*?)(?=\s+[ABCD]\. |$)',q['prompt']))
    choice_checks.append(dict(id=q['id'],reviewed_answer=meaning,key_points_to=options.get(q['answer']),matches=options.get(q['answer'])==meaning))
audit['ground_truth']['choice']=choice_checks

json_key_checks=[]
chinese_numbers={'一':1,'兩':2,'二':2,'三':3,'四':4,'五':5,'六':6,'八':8,'十':10}
for q in questions:
    if q['task']!='json': continue
    template=(int(q['id'][2:])-1)%10+1
    source=q['prompt'].split('原文：',1)[1]
    if template==1:
        match=re.fullmatch(r'我要([兩四六八十])份(.+)。',source)
        derived={'item':match[2],'qty':chinese_numbers[match[1]]}
    elif template==2:
        derived={'city':re.search(r'打算到(.+)，',source)[1],'confirmed':False}
        assert '還沒確認' in source
    elif template==3:
        match=re.fullmatch(r'姓名是(.+)，電子郵件為 (.+)，沒有留下電話。',source)
        derived={'name':match[1],'email':match[2],'phone':None}
    elif template==4:
        match=re.fullmatch(r'我要(.+)，另外再加(.+)。',source)
        derived={'items':list(dict.fromkeys(match[1].split('、')+[match[2]]))}
    elif template==5:
        hour=chinese_numbers[re.search(r'下午([一二三四五])點三十分',source)[1]]+12
        assert '採線上進行' in source and '沒有實體會議室' in source
        derived={'time':f'{hour:02}:30','online':True,'room':None}
    elif template==6:
        derived={'amount':int(re.search(r'新台幣 (\d+) 元',source)[1]),'currency':'TWD','paid':True}
        assert '已付款' in source
    elif template==7:
        match=re.search(r'收件人(.+)，送往(.+)，內裝',source)
        derived={'recipient':{'name':match[1],'city':match[2]},'fragile':True}
        assert '已標示易碎' in source
    elif template==8:
        derived={'title':re.search(r'任務名稱「(.+)」',source)[1],'done':False,'tags':[]}
        assert '尚未完成' in source and '沒有設定任何標籤' in source
    elif template==9:
        match=re.search(r'更正，改成 (\d+) 份(.+)，先前',source)
        derived={'item':match[2],'qty':int(match[1])}
    else:
        match=re.fullmatch(r'(.+)留言：「(.+)」',source)
        derived={'author':match[1],'message':match[2]}
    json_key_checks.append(dict(id=q['id'],template=template,derived=derived,matches=evaluate.canonical_json(derived)==evaluate.canonical_json(q['answer'])))
audit['ground_truth']['json']=json_key_checks

primary=rows_by_run[runs[1]]
disagreements=[]
patterns=Counter()
by_task={}
for q in questions:
    pattern=''.join(primary[label]['formal'][q['id']]['correct'] for label in labels)
    patterns[pattern]+=1
    state='all_correct' if pattern=='111' else 'all_wrong' if pattern=='000' else 'disagreement'
    by_task.setdefault(q['task'],Counter())[state]+=1
    if state=='disagreement':
        item=dict(id=q['id'],task=q['task'],prompt=q['prompt'],expected=evaluate.canonical_json(q['answer']))
        item.update({label:primary[label]['formal'][q['id']]['output'].strip() for label in labels})
        item.update({label+'_correct':int(primary[label]['formal'][q['id']]['correct']) for label in labels})
        disagreements.append(item)
audit['agreement']={'pattern_order':labels,'patterns':dict(patterns),'by_task':by_task,'disagreements':disagreements}

def same_numeric_value(a,b):
    if isinstance(a,bool) or isinstance(b,bool): return type(a) is type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)): return Decimal(str(a))==Decimal(str(b))
    if type(a) is not type(b): return False
    if isinstance(a,dict): return a.keys()==b.keys() and all(same_numeric_value(a[k],b[k]) for k in a)
    if isinstance(a,list): return len(a)==len(b) and all(same_numeric_value(x,y) for x,y in zip(a,b))
    return a==b

for label in labels:
    rows=list(primary[label]['formal'].values())
    stats={}
    for task in ('math','choice','json'):
        group=[r for r in rows if r['task']==task]
        stats[task]=dict(correct=sum(int(r['correct']) for r in group),n=len(group),
                         median_tps=median(float(r['generation_tps']) for r in group),
                         min_tps=min(float(r['generation_tps']) for r in group),max_tps=max(float(r['generation_tps']) for r in group),
                         median_output_tokens=median(int(r['output_tokens']) for r in group),
                         median_ttft_ms=median(float(r['ttft_ms']) for r in group),
                         median_total_ms=median(float(r['total_ms']) for r in group))
    errors=[]
    numeric_rescues=0
    boolean_values={}
    for row in rows:
        if row['task']!='json': continue
        clean=row['output'].strip()
        match=re.fullmatch(r'```(?:json)?\s*\n?(.*?)\n?```',clean,re.S)
        if match: clean=match.group(1).strip()
        parsed=evaluate.parse_json(clean)
        expected=evaluate.parse_json(row['expected'])
        exact=evaluate.canonical_json(parsed)==evaluate.canonical_json(expected)
        if not exact:
            numeric_rescues+=same_numeric_value(parsed,expected)
            errors.append(dict(id=row['id'],template=(int(row['id'][2:])-1)%10+1,expected=expected,actual=parsed,
                               root_type=type(parsed).__name__,numeric_equality_only_would_rescue=same_numeric_value(parsed,expected)))
    for q in questions:
        if q['task']=='json':
            for key,value in q['answer'].items():
                if isinstance(value,bool): boolean_values.setdefault(key,set()).add(value)
    stats['json_content_errors_after_fence']=errors
    stats['numeric_equality_only_rescues']=numeric_rescues
    stats['json_boolean_answer_values']={k:sorted(v) for k,v in boolean_values.items()}
    stats['repeat_formal_identical']=sum(primary[label]['formal'][qid]['output']==rows_by_run[runs[0]][label]['formal'][qid]['output'] for qid in by_id)
    telemetry={}
    directory=BASE/'results'/runs[1]/label
    with (directory/'gpu-memory.csv').open(encoding='utf-8-sig',newline='') as file:
        gpu_rows=list(csv.DictReader(file))
    times=[datetime.fromisoformat(r['utc']) for r in gpu_rows]
    intervals=[(b-a).total_seconds()*1000 for a,b in zip(times,times[1:])]
    for phase in sorted({r['phase'] for r in gpu_rows}):
        group=[r for r in gpu_rows if r['phase']==phase]
        values=[int(r['gpu_used_mib']) for r in group]
        telemetry[phase]=dict(samples=len(group),min_gpu_mib=min(values),max_gpu_mib=max(values))
    stored_summary=next(r for r in json.loads((directory.parent/'summary.json').read_text(encoding='utf-8')) if r['model']==label)
    infer=[r for r in gpu_rows if r['phase'] in ('pilot','formal')]
    memory_computed={
        'baseline_gpu_mib':median(int(r['gpu_used_mib']) for r in gpu_rows if r['phase']=='baseline'),
        'peak_gpu_mib':max(int(r['gpu_used_mib']) for r in gpu_rows),
        'inference_peak_gpu_mib':max(int(r['gpu_used_mib']) for r in infer),
        'server_peak_dedicated_mib':max(float(r['server_dedicated_mib']) for r in infer if r['server_dedicated_mib']!=''),
        'server_peak_shared_mib':max(float(r['server_shared_mib']) for r in infer if r['server_shared_mib']!=''),
    }
    for field,value in memory_computed.items():
        if value!=stored_summary[field]: audit['summary_mismatches'].append([runs[1],label,'memory',field,value,stored_summary[field]])
    log=(directory/'server.log').read_text(encoding='utf-8',errors='replace')
    stats['telemetry']=dict(phase_summary=telemetry,median_interval_ms=median(intervals),max_interval_ms=max(intervals),
                           offloaded_layers=re.findall(r'offloaded\s+(\d+/\d+)\s+layers',log),
                           gpu_model_buffers_mib=[float(x) for x in re.findall(r'CUDA0 model buffer size\s*=\s*([\d.]+)',log)],
                           gpu_kv_buffers_mib=[float(x) for x in re.findall(r'CUDA0 KV buffer size\s*=\s*([\d.]+)',log)],
                           sum_request_total_ms=sum(float(r['total_ms']) for r in rows),
                           numeric_timing_samples=len(rows))
    audit['models'][label]=stats

assert all(item['matches'] for item in audit['file_checks'])
assert all(item['matches'] for item in audit['archived_response_checks'])
assert all(item['matches'] for item in math_checks)
assert all(item['matches'] for item in choice_checks)
assert all(item['matches'] for item in json_key_checks)
assert not audit['score_mismatches'] and not audit['summary_mismatches'] and not audit['row_validation_errors']
(OUT/'second-review-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'second-review-disagreements.csv').open('w',encoding='utf-8-sig',newline='') as file:
    writer=csv.DictWriter(file,fieldnames=list(disagreements[0]))
    writer.writeheader()
    writer.writerows(disagreements)
print('960 rows validated; stored grades and summaries match; dataset hashes match.')
print('Ground truth math:',len(math_checks),'choice:',len(choice_checks),'JSON:',len(json_key_checks))
print('Agreement:',json.dumps(audit['agreement']['by_task']))
for label,stats in audit['models'].items():
    print(label,'JSON content error IDs:',[r['id'] for r in stats['json_content_errors_after_fence']], 'numeric-only rescues:',stats['numeric_equality_only_rescues'])
    print('Task TPS / output tokens:',[(t,round(stats[t]['median_tps'],2),stats[t]['median_output_tokens']) for t in ('math','choice','json')])
    print('Sample interval:',stats['telemetry']['median_interval_ms'],stats['telemetry']['max_interval_ms'])
