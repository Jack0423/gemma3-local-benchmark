from run_v4 import *
from analyze_v4 import analyze,loadrows,bench
from rescore_v3 import verify,rescore
import zipfile
def audit():
 verify_freeze()
 assert validate()==read(R/'validation1.json')==read(R/'validation2.json')
 checks={}
 tasks,formal,repeat=design()
 for m in M:
  h={(r['condition'],r['question_id']):r for r in correct_historical()[0] if r['model']==m}
  t=read(R/m/'tokens.json');assert set(t)==set(map(key,tasks))
  assert all(t[key(q)]['n']+q['limit']<=2048 for q in tasks)
  assert any(read(p)['grade']['correct'] for p in (R/m).glob('precheck-*/smoke.json'))
  checks[m]={}
  for kind,qs in [('formal',formal),('repeat',repeat)]:
   files={p.stem:p for p in (R/m/kind).glob('*.json')}
   assert set(files)==set(map(key,qs)) and len(files)==len(qs)
   for q in qs:
    k=key(q);r=read(files[k])
    assert not r['error'] and r['finish_reason'] in ('length','stop')
    assert r['input_tokens']==t[k]['n'] and r['output_tokens']<=q['limit']
    assert r['timings'].get('prompt_n',r['input_tokens'])==r['input_tokens']
    assert read(R/m/r['session']/'command.json')==read(OLD[1]/m/'command.json')
    assert (R/m/r['session']/'offload.json').is_file()
    ref=meta(m,q);ref.update(grade(q,r['raw_output'],q['condition']))
    if kind=='repeat':ref.update(repro(r,h[q['condition'],q['id']]))
    assert all(js(r[f])==js(v) for f,v in ref.items()),(m,k)
   checks[m][kind]=dict(Counter(q['condition'] for q in qs))
  assert not list((R/m).glob('*/*.raw'))
 orig=read(R/'history.json');now=history();assert all(now.get(k)==v for k,v in orig.items())
 return checks
def pack():
 target=ROOT/'Gemma3-v4-supplement.zip'
 tmp=target.with_suffix('.partial')
 files=[p for d in [V,R,REPORT,H,*OLD] for p in d.rglob('*') if p.is_file() and p.name!='package.json' and '__pycache__' not in p.parts and p.suffix in ('.json','.jsonl','.log','.csv','.py','.md','.txt','.cmd') and p.name not in ('worker.log','worker-error.log') and 'tmmlu_source' not in p.parts]
 files+=[ROOT/n for n in ['Run-V4-Tests.cmd','Analyze-V4-Results.cmd','experiment/run_suite.py','experiment/model-integrity.json','experiment/formal.jsonl']]
 with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as z:
  for p in sorted(set(files)):
   b=p.read_bytes()
   assert not re.search(rb'(?:hf_[A-Za-z0-9]{28,}|sk-[A-Za-z0-9_-]{32,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',b),p
   z.writestr(p.relative_to(ROOT).as_posix(),b)
 with zipfile.ZipFile(tmp) as z:
  assert z.testzip() is None and all(z.read(p.relative_to(ROOT).as_posix())==p.read_bytes() for p in files)
  assert len([n for n in z.namelist() if '/formal/' in n and n.endswith('.json')])==1080
 tmp.replace(target)
 h=sha(target)
 target.with_suffix('.zip.sha256').write_text(h+'  '+target.name+'\n',encoding='ascii')
 return dict(path=str(target),size=target.stat().st_size,sha256=h,verified=True)
def report(s,a,seconds):
 REPORT.mkdir(exist_ok=True)
 txt=['# Gemma 3 本機補測 v4','',f'正式 1080 筆，另有歷史抽測 60 筆。推論階段含載入與抽測共 {seconds/60:.1f} 分鐘。','',
 '|配置|v3 原始 /230|事後 /230|自編 /60|TMMLU+ /100|A|B|C|D|C 截斷|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 for m,z in s.items():
  h=a['history'];c=z['controls']
  txt.append('|'+ '|'.join(map(str,[m,h['strict']['totals'][m],h['numeric']['totals'][m],z['custom']['correct'],z['tmmlu']['correct'],*[c[k]['correct'] for k in 'ABCD'],c['C']['truncated']]))+'|')
 txt+=['','A、B 為直接回答 128、1024，C、D 為逐步計算 128、1024。每格 100 題，採數值評分。A、D 取自 v3，驅動從 621.01 變為 621.47，跨期比較僅供探索。重跑全部 A、D 需另做 600 次。v3 的 27B 推理階段曾有遊戲活動，延遲不做跨期效能結論。','',
 '## 配對差異與未校正的 95% 區間','', '|題庫|前者|後者|差異（百分點）|區間|Holm p（三組）|跨兩套新題 Holm p|','|---|---|---|---:|---|---:|---:|']
 for r in h['strict']['pairs']+h['numeric']['pairs']+a['pairs'][:6]:
  txt.append('|{dataset}|{a}|{b}|{diff_pp:+.2f}|[{low:+.2f}, {high:+.2f}]|{p_holm:.4f}|'.format(**r)+(f"{r['holm6']:.4f}" if 'holm6' in r else '—')+'|')
 txt+=['','各題庫分開解讀。原始 v3 和放寬「答案」兩字的事後分析有別。TMMLU+ 是 10 科分層抽樣的 100 題，自訂零樣本提示，可能受訓練資料污染，不能與官方排名直接比較。自編題未經外部校準。未達顯著不能推論等效。27B 對 12B 同時改變規模與量化，量化對照應看兩個 12B。','',
 '## 各任務、抽測與效能','']
 for m,z in s.items():
  txt+=['### '+m,'', '自編答對數為 '+ '、'.join(f"{k} {v['correct']}/{v['n']}" for k,v in z['custom_by'].items())+'。','']
  for k,g in z['repro'].items():txt.append(f"- {k} 抽測 10 題，逐字相同 {g['same_text']}，末值相同 {g['same_final']}，嚴格判定相同 {g['same_strict']}，數值判定相同 {g['same_numeric']}。")
  for k in ['bench_v2','bench_v4']:
   if k in z:
    b=z[k];txt.append(f"- {k} 獨立五次，pp512 {b['pp512'][0]:.1f}、tg128 {b['tg128'][0]:.1f} token/s，程序專用峰值 {b['server_dedicated_mib']['peak']} MiB。")
  txt+=['','|條件|嚴格正確|格式失分|無可解析末值|截斷|輸出平均|中位|P95|平均毫秒|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
  for k,c in z['controls'].items():
   o=c['output_tokens'];txt.append(f"|{k}|{c['strict']}|{c['format_errors']}|{c['missing']}|{c['truncated']}|{o['mean']:.1f}|{o['median']}|{o['p95']:.1f}|{c['total_ms']['mean']:.1f}|")
  e=next(x for x in a['effects'] if x['model']==m and x['score']=='correct' and x['effect']=='D-B-C+A')
  txt+=['',f"交互作用（D−B）−（C−A）為 {e['diff_pp']:+.1f} 個百分點，配對 95% 區間 [{e['low']:.1f}, {e['high']:.1f}]。",'']
 (REPORT/'01_實驗結果總覽.md').write_text('\n'.join(txt),encoding='utf8')
def finish():
 status('audit',formal=1080,repeat=60)
 verify();rescore();checks=audit()
 s,a=analyze();assert (s,a)==analyze(False)
 assert read(R/'summary_v4.json')==s and read(R/'statistical_analysis.json')==a
 seconds=(datetime.fromisoformat(read(R/'inference_end.json')['utc'])-datetime.fromisoformat(read(R/'start.json')['utc'])).total_seconds()
 report(s,a,seconds)
 save(R/'audit_report.json',dict(time=v1.now(),checks=checks,formal=1080,repeat=60,history_intact=True,paired_recomputed=True,raw_regraded=True,manifest_verified=True,seconds=seconds,scope='第一、二優先。未製作第三優先圖表與試算表。'))
 status('audited',formal=1080,repeat=60)
 info=pack();save(R/'package.json',info);status('complete',formal=1080,repeat=60,**info)
if __name__=='__main__':
 with v1.suite_guard():finish()

