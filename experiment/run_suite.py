"""Run all three local Gemma configurations with fixed settings and raw GPU telemetry."""
import argparse
from contextlib import contextmanager
import csv
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import threading
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT = ROOT / 'experiment'
SERVER = ROOT / 'llama.cpp' / 'llama-server.exe'
MODELS = [
    ('12b-q4', 'google_gemma-3-12b-it-Q4_K_M.gguf'),
    ('12b-q8', 'google_gemma-3-12b-it-Q8_0.gguf'),
    ('27b-iq3', 'google_gemma-3-27b-it-IQ3_M.gguf'),
]
SETTINGS = ['--no-mmproj','-ngl','all','-c','2048','-np','1','--fit','off',
            '-fa','on','-b','512','-ub','128','--seed','42','--no-cache-prompt',
            '--host','127.0.0.1','--port','8080','-lv','4']

def now():
    return datetime.now(timezone.utc).isoformat()

class LargeValue(C.Union):
    _fields_ = [('largeValue', C.c_longlong), ('doubleValue', C.c_double)]
class FormattedValue(C.Structure):
    _anonymous_ = ('value',)
    _fields_ = [('status', W.DWORD), ('value', LargeValue)]
class CounterItem(C.Structure):
    _fields_ = [('name', W.LPWSTR), ('value', FormattedValue)]

class GPUMemory:
    """Read WDDM per-process counters; preserve unavailability instead of claiming zero."""
    def __init__(self):
        self.dll = C.WinDLL('pdh.dll')
        self.query = W.HANDLE()
        self.dll.PdhOpenQueryW.argtypes = [W.LPCWSTR, C.c_size_t, C.POINTER(W.HANDLE)]
        self.dll.PdhAddEnglishCounterW.argtypes = [W.HANDLE,W.LPCWSTR,C.c_size_t,C.POINTER(W.HANDLE)]
        self.dll.PdhCollectQueryData.argtypes = [W.HANDLE]
        self.dll.PdhGetFormattedCounterArrayW.argtypes = [W.HANDLE,W.DWORD,C.POINTER(W.DWORD),C.POINTER(W.DWORD),C.c_void_p]
        self.dll.PdhCloseQuery.argtypes = [W.HANDLE]
        if self.dll.PdhOpenQueryW(None, 0, C.byref(self.query)) != 0:
            raise RuntimeError('PdhOpenQueryW failed')
        self.counters = {}
        for metric in ('Shared Usage','Dedicated Usage'):
            handle = W.HANDLE()
            status = self.dll.PdhAddEnglishCounterW(self.query,rf'\GPU Process Memory(*)\{metric}',0,C.byref(handle))
            if status != 0:
                raise RuntimeError(f'PdhAddEnglishCounterW failed: {status}')
            self.counters[metric] = handle
    def sample(self, pid):
        if self.dll.PdhCollectQueryData(self.query) != 0:
            return '', ''
        result = []
        for handle in self.counters.values():
            size, count = W.DWORD(), W.DWORD()
            self.dll.PdhGetFormattedCounterArrayW(handle,0x400,C.byref(size),C.byref(count),None)
            if size.value == 0:
                result.append('')
                continue
            buffer = C.create_string_buffer(size.value)
            status = self.dll.PdhGetFormattedCounterArrayW(handle,0x400,C.byref(size),C.byref(count),buffer)
            if status != 0:
                result.append('')
                continue
            items = C.cast(buffer,C.POINTER(CounterItem))
            matches = [items[i].value.largeValue for i in range(count.value)
                       if items[i].name.startswith(f'pid_{pid}_') and items[i].value.status in (0,1)]
            result.append(round(sum(matches)/1048576,3) if matches else '')
        return tuple(result)
    def close(self):
        self.dll.PdhCloseQuery(self.query)

class Monitor:
    def __init__(self, path):
        self.path, self.phase, self.server_pid = path, 'baseline', None
        self.rows = []
        self.error = None
        self.process = subprocess.Popen(['nvidia-smi','--id=0','--query-gpu=memory.used,memory.total,utilization.gpu',
                                         '--format=csv,noheader,nounits','-lms','200'],
                                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def run(self):
        memory = None
        try:
            memory = GPUMemory()
        except Exception as exc:
            self.error = repr(exc)
        fields = ['utc','phase','gpu_used_mib','gpu_total_mib','gpu_util_pct',
                  'server_shared_mib','server_dedicated_mib','server_pid']
        with self.path.open('x',encoding='utf-8-sig',newline='') as file:
            writer = csv.DictWriter(file,fieldnames=fields)
            writer.writeheader()
            for line in self.process.stdout:
                parts = [v.strip() for v in line.split(',')]
                if len(parts)!=3:
                    continue
                shared, dedicated = ('','')
                if memory is not None and self.server_pid:
                    try:
                        shared, dedicated = memory.sample(self.server_pid)
                    except Exception as exc:
                        self.error = repr(exc)
                row = dict(utc=now(),phase=self.phase,gpu_used_mib=int(parts[0]),
                           gpu_total_mib=int(parts[1]),gpu_util_pct=int(parts[2]),
                           server_shared_mib=shared,server_dedicated_mib=dedicated,
                           server_pid=self.server_pid or '')
                writer.writerow(row)
                file.flush()
                self.rows.append(row)
        if memory:
            memory.close()
    def stop(self):
        self.process.terminate()
        self.process.wait(timeout=10)
        self.thread.join(timeout=10)

def stop_existing():
    exe = str(SERVER).replace("'", "''")
    script = ("$ErrorActionPreference='Stop'; "
              "if (Get-Process -Name llama-server -ErrorAction SilentlyContinue) { "
              "Get-CimInstance Win32_Process -Filter \"Name = 'llama-server.exe'\" | "
              f"Where-Object {{ $_.ExecutablePath -eq '{exe}' "
              r"-and $_.CommandLine -match '--port\s+8080(?:\s|$)' } | "
              "ForEach-Object { Stop-Process -Id $_.ProcessId } }")
    subprocess.run(['powershell.exe','-NoProfile','-Command',script],check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)

def find_model(filename, wait=True):
    deadline = time.monotonic()+7200
    last_notice = 0
    while True:
        found = list((ROOT/'huggingface'/'hub').glob(f'models--bartowski--*/snapshots/*/{filename}'))
        if len(found)==1:
            return found[0]
        if not wait or time.monotonic()>deadline:
            raise FileNotFoundError(filename)
        if time.monotonic()-last_notice>30:
            print(f'Waiting for download: {filename}',flush=True)
            last_notice=time.monotonic()
        time.sleep(5)

def wait_healthy(process):
    deadline=time.monotonic()+300
    while time.monotonic()<deadline:
        if process.poll() is not None:
            raise RuntimeError(f'Server exited: {process.returncode}')
        try:
            with urlopen('http://127.0.0.1:8080/health',timeout=2) as response:
                if json.load(response).get('status')=='ok':
                    return
        except Exception:
            pass
        time.sleep(1)
    raise TimeoutError('Server startup timed out')

def metrics(csv_path):
    with csv_path.open(encoding='utf-8-sig',newline='') as file:
        rows=list(csv.DictReader(file))
    result={'n':len(rows),'correct':sum(int(r['correct']) for r in rows)}
    for task in ('math','choice','json'):
        group=[r for r in rows if r['task']==task]
        result[task+'_n']=len(group)
        result[task+'_correct']=sum(int(r['correct']) for r in group)
    result['json_valid']=sum(int(r['json_valid']) for r in rows if r['task']=='json')
    result['truncated']=sum(r['finish_reason']=='length' for r in rows)
    for field in ('ttft_ms','total_ms','generation_tps','output_tokens'):
        values=[float(r[field]) for r in rows if r[field]!='']
        result['median_'+field]=statistics.median(values) if values else None
        result[field+'_available']=len(values)
    return result

def write_summary(run_dir, summaries):
    (run_dir/'summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    if not summaries:
        return
    flat=[]
    for item in summaries:
        base={k:v for k,v in item.items() if not isinstance(v,(dict,list))}
        for suite in ('pilot','formal'):
            if suite in item:
                flat.append(dict(base,suite=suite,**item[suite]))
    if flat:
        fields=list(dict.fromkeys(k for row in flat for k in row))
        with (run_dir/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as file:
            writer=csv.DictWriter(file,fieldnames=fields)
            writer.writeheader()
            writer.writerows(flat)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pilot-only',action='store_true')
    parser.add_argument('--only',choices=[m[0] for m in MODELS])
    args=parser.parse_args()
    run_dir=EXPERIMENT/'results'/datetime.now().strftime('%Y%m%d-%H%M%S')
    run_dir.mkdir(parents=True)
    print(f'RUN_DIR={run_dir}',flush=True)
    version=subprocess.check_output([str(SERVER),'--version'],text=True,stderr=subprocess.STDOUT)
    environment=dict(created_utc=now(),server_version=version,settings=SETTINGS,
                     hardware=subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version,memory.total','--format=csv'],text=True),
                     question_sha256={name:hashlib.sha256((EXPERIMENT/f'{name}.jsonl').read_bytes()).hexdigest() for name in ('pilot','formal')},
                     note='Synthetic fixed set: reading has 25 passages / 50 questions; JSON has 10 templates x 5. One run per configuration. 200ms nominal GPU sampling.')
    (run_dir/'environment.json').write_text(json.dumps(environment,ensure_ascii=False,indent=2),encoding='utf-8')
    summaries=[]
    stop_existing()
    for label, filename in MODELS:
        if args.only and args.only!=label:
            continue
        model=find_model(filename)
        print(f'START {label}',flush=True)
        model_dir=run_dir/label
        model_dir.mkdir()
        monitor=Monitor(model_dir/'gpu-memory.csv')
        process=None
        try:
            time.sleep(2)
            monitor.phase='loading'
            with (model_dir/'server.log').open('w',encoding='utf-8') as log:
                command=[str(SERVER),'-m',str(model),'--alias',label]+SETTINGS
                (model_dir/'command.json').write_text(json.dumps(command,indent=2),encoding='utf-8')
                process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
                monitor.server_pid=process.pid
                wait_healthy(process)
                monitor.phase='loaded_idle'
                time.sleep(2)
                for suite in (['pilot'] if args.pilot_only else ['pilot','formal']):
                    monitor.phase=suite
                    output=model_dir/f'{suite}.csv'
                    completed=subprocess.run([sys.executable,'-u',str(EXPERIMENT/'evaluate.py'),
                                              str(EXPERIMENT/f'{suite}.jsonl'),str(output)],
                                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                                             encoding='utf-8',errors='replace',env={**__import__('os').environ,'PYTHONIOENCODING':'utf-8'})
                    (model_dir/f'{suite}.log').write_text(completed.stdout,encoding='utf-8')
                    print(completed.stdout,flush=True)
                    if completed.returncode:
                        raise RuntimeError(f'{suite} failed ({completed.returncode})')
                    expected=10 if suite=='pilot' else 150
                    if metrics(output)['n']!=expected:
                        raise RuntimeError('Incomplete evaluation')
                monitor.phase='post_idle'
                time.sleep(1)
        finally:
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=30)
            monitor.stop()
        baseline=[r['gpu_used_mib'] for r in monitor.rows if r['phase']=='baseline']
        infer=[r for r in monitor.rows if r['phase'] in ('pilot','formal')]
        shared=[r['server_shared_mib'] for r in infer if r['server_shared_mib']!='']
        dedicated=[r['server_dedicated_mib'] for r in infer if r['server_dedicated_mib']!='']
        text=(model_dir/'server.log').read_text(encoding='utf-8',errors='replace')
        offloaded=re.findall(r'offloaded\s+(\d+)/(\d+)\s+layers',text)
        result=dict(model=label,model_path=str(model),weight_bytes=model.stat().st_size,
                    baseline_gpu_mib=statistics.median(baseline) if baseline else None,
                    peak_gpu_mib=max(r['gpu_used_mib'] for r in monitor.rows),
                    inference_peak_gpu_mib=max(r['gpu_used_mib'] for r in infer),
                    server_peak_shared_mib=max(shared) if shared else None,
                    server_peak_dedicated_mib=max(dedicated) if dedicated else None,
                    shared_counter_samples=len(shared),counter_error=monitor.error,
                    offloaded_layers=offloaded[-1][0]+'/'+offloaded[-1][1] if offloaded else None)
        result['peak_minus_baseline_mib']=result['peak_gpu_mib']-result['baseline_gpu_mib']
        for suite in ('pilot','formal'):
            if (model_dir/f'{suite}.csv').exists():
                result[suite]=metrics(model_dir/f'{suite}.csv')
        summaries.append(result)
        write_summary(run_dir,summaries)
        print('COMPLETE '+json.dumps(result,ensure_ascii=False),flush=True)
    reporter=EXPERIMENT/'report_results.py'
    if reporter.exists():
        subprocess.run([sys.executable,str(reporter),str(run_dir)],check=True)
    print('ALL_COMPLETE',flush=True)

@contextmanager
def suite_guard():
    import msvcrt
    with (EXPERIMENT/'suite.lock').open('a+b') as suite_lock:
        suite_lock.seek(0)
        try:
            msvcrt.locking(suite_lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit('An evaluation suite is already running.')
        try:
            yield
        finally:
            suite_lock.seek(0)
            msvcrt.locking(suite_lock.fileno(),msvcrt.LK_UNLCK,1)

if __name__=='__main__':
    with suite_guard():
        main()
