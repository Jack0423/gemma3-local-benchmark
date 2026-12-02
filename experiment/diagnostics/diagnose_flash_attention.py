"""Check whether unexpectedly low Q4 scores change with Flash Attention disabled."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen
sys.path.insert(0,r'F:\LocalLLM\experiment')
import evaluate

root=Path(r'F:\LocalLLM')
model=next((root/'huggingface'/'hub').glob('models--bartowski--*/snapshots/*/google_gemma-3-12b-it-Q4_K_M.gguf'))
out=root/'experiment'/'diagnostics'
out.mkdir(exist_ok=True)
with (out/'fa-off-server.log').open('w',encoding='utf-8') as log:
    command=[str(root/'llama.cpp'/'llama-server.exe'),'-m',str(model),'--no-mmproj',
             '-ngl','all','-c','2048','-np','1','--fit','off','-fa','off','-b','512',
             '-ub','128','--seed','42','--no-cache-prompt','--host','127.0.0.1','--port','8083']
    process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        evaluate.BASE_URL='http://127.0.0.1:8083'
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError('Diagnostic server exited')
            try:
                with urlopen(evaluate.BASE_URL+'/health',timeout=2) as response:
                    if json.load(response).get('status')=='ok':
                        break
            except Exception:
                pass
            time.sleep(1)
        model_id=evaluate.model_id()
        evaluate.generate('Reply with only the digit 1.',model_id)
        rows=[]
        for question in evaluate.load_questions(root/'experiment'/'pilot.jsonl'):
            result=evaluate.generate(question['prompt'],model_id)
            correct,valid=evaluate.grade(question['task'],result['output'],question['answer'])
            rows.append(dict(id=question['id'],output=result['output'],correct=int(correct),json_valid=valid))
        (out/'fa-off-pilot.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
        with (root/'experiment'/'results'/'20261120-201416'/'12b-q4'/'pilot.csv').open(encoding='utf-8-sig') as file:
            original={row['id']:row['output'] for row in csv.DictReader(file)}
        print(json.dumps(dict(correct=sum(row['correct'] for row in rows),n=len(rows),
                              identical_outputs=sum(row['output']==original[row['id']] for row in rows)),ensure_ascii=False),flush=True)
    finally:
        process.terminate()
        process.wait(timeout=30)
