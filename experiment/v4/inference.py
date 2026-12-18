from score_v4 import *
from contextlib import contextmanager
from urllib.request import Request,urlopen
def append(p,row):
 with p.open('a',encoding='utf8') as f:
  f.write(js(row)+'\n');f.flush();os.fsync(f.fileno())
def status(state,**kw):
 d=dict(state=state,time=v1.now(),**kw)
 save(R/'progress.json',d);print(js(d),flush=True)
def idle():
 import socket
 while True:
  used,util=map(int,cmd('nvidia-smi','--id=0','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits').split(','))
  with socket.socket() as s:
   try:s.bind(('127.0.0.1',8080));free=True
   except OSError:free=False
  if used<2300 and util<30 and free:return
  status('waiting',gpu_mib=used,util=util,port_free=free);time.sleep(60)
@contextmanager
def server(m,phase):
 idle()
 path=v1.find_model(dict(v1.MODELS)[m],False)
 ref=read(R/'environment.json')['models'][m]
 assert ref['mtime']==path.stat().st_mtime_ns and ref['size_bytes']==path.stat().st_size
 cmdline=[str(v1.SERVER),'-m',str(path),'--alias',m]+v1.SETTINGS
 assert cmdline==read(OLD[1]/m/'command.json')
 folder=R/m/(phase+datetime.now().strftime('-%Y%m%d-%H%M%S-%f'))
 folder.mkdir(parents=True)
 save(folder/'command.json',cmdline)
 mon=v1.Monitor(folder/'gpu-memory.csv');proc=None
 try:
  time.sleep(2);mon.phase='loading'
  with (folder/'server.log').open('w',encoding='utf8') as log:
   proc=subprocess.Popen(cmdline,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
   mon.server_pid=proc.pid;v1.wait_healthy(proc)
   with urlopen(old.BASE+'/v1/models',timeout=10) as f:assert json.load(f)['data'][0]['id']==m
   text=(folder/'server.log').read_text(encoding='utf8',errors='replace')
   a,b=re.findall(r'offloaded (\d+)/(\d+) layers to GPU',text)[-1];assert a==b and int(a)>0
   info=dict(layers=a+'/'+b,types=re.findall(r'type (\w+):\s+(\d+) tensors',text),file_type=re.findall(r'file type\s+= (.*)',text),size=re.findall(r'file size\s+= (.*)',text))
   save(folder/'offload.json',info)
   mon.phase=phase
   yield folder,mon
 finally:
  if proc and proc.poll() is None:proc.terminate();proc.wait(timeout=30)
  mon.stop()
  save(folder/'monitor.json',dict(samples=len(mon.rows),error=mon.error))
def post(path,**payload):
 return urlopen(Request(old.BASE+'/'+path,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=300)
def messages(q):
 return ([dict(role='system',content=q['system'])] if q.get('system') else [])+[dict(role='user',content=q['prompt'])]
def tokens(q):
 with post('apply-template',messages=messages(q)) as f:s=json.load(f)['prompt']
 with post('tokenize',content=s,add_special=True,parse_special=True) as f:n=len(json.load(f)['tokens'])
 return dict(n=n,template=s)
def generate(m,q):
 # v2 streaming request, retain the usage field too
 parts=[];first=None;finish=None;usage={};timings={}
 start=time.perf_counter()
 with post('v1/chat/completions',model=m,messages=messages(q),stream=True,stream_options={'include_usage':True},temperature=0,max_tokens=q['limit'],cache_prompt=False) as f:
  for raw in f:
   if not raw.startswith(b'data:'):continue
   data=raw[5:].strip()
   if data==b'[DONE]':break
   ev=json.loads(data)
   if ev.get('error'):raise RuntimeError(ev['error'])
   usage.update(ev.get('usage') or {});timings.update(ev.get('timings') or {})
   for c in ev.get('choices',[]):
    s=c.get('delta',{}).get('content')
    if s:first=first or time.perf_counter();parts.append(s)
    finish=c.get('finish_reason') or finish
 return dict(raw_output=''.join(parts),ttft_ms=(first-start)*1000 if first else None,total_ms=(time.perf_counter()-start)*1000,finish_reason=finish,input_tokens=usage.get('prompt_tokens'),output_tokens=usage.get('completion_tokens'),generation_tps=timings.get('predicted_per_second'),timings=timings)
smoke=dict(id='smoke',task='logic',answer='C',prompt='請只輸出大寫字母 C。',limit=12)
if __name__=='__main__':
 with v1.suite_guard(),server(M[-1],'probe') as (d,mon):
  z=tokens(smoke);r=generate(M[-1],smoke)
  print(z,r);save(d/'probe.json',[z,r])
