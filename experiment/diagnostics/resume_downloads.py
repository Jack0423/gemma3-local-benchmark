"""Resume the two sequential partial GGUF files with validated HTTP ranges and SHA256."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import threading
import time
from urllib.request import Request, urlopen

ROOT=Path(r'F:\LocalLLM\huggingface\hub')
SPECS=[
 dict(repo='bartowski/google_gemma-3-12b-it-GGUF',filename='google_gemma-3-12b-it-Q8_0.gguf',size=12509949984,sha='da78c6801f4fae0061780cdd0c12cf7b1deb4459587dca1c2d3c1c11528b60e1'),
 dict(repo='bartowski/google_gemma-3-27b-it-GGUF',filename='google_gemma-3-27b-it-IQ3_M.gguf',size=12546790016,sha='33c07cf49428853aa63f22f3a95cf05436cdb65ec908d56b02e1098c691e5c1a'),
]
CHUNK=64*1024*1024
LOCK=threading.Lock()

def download(spec):
    directory=ROOT/('models--'+spec['repo'].replace('/','--'))
    revision=(directory/'refs'/'main').read_text().strip()
    final=directory/'snapshots'/revision/spec['filename']
    if final.exists():
        return
    partial=directory/'blobs'/(spec['sha']+'.downloadInProgress')
    state_path=directory/'blobs'/(spec['sha']+'.ranges.json')
    if state_path.exists():
        state=json.loads(state_path.read_text())
    else:
        with partial.open('rb') as file:
            prefix=file.seek(0,2)
        state={'prefix':prefix,'completed':[],'size':spec['size']}
        state_path.write_text(json.dumps(state))
    prefix=state['prefix']
    if prefix>spec['size'] or state['size']!=spec['size']:
        raise RuntimeError('Invalid partial size')
    print(spec['filename'],f'resuming {prefix/1e9:.2f}/{spec["size"]/1e9:.2f} GB',flush=True)
    def segment(start):
        end=min(start+CHUNK,spec['size'])-1
        if start in state['completed']:
            return
        url=f'https://huggingface.co/{spec["repo"]}/resolve/{revision}/{spec["filename"]}?download=true&range_start={start}'
        for attempt in range(5):
            try:
                request=Request(url,headers={'Range':f'bytes={start}-{end}'})
                with urlopen(request,timeout=60) as response:
                    expected=f'bytes {start}-{end}/{spec["size"]}'
                    if response.status!=206 or response.headers.get('Content-Range')!=expected:
                        raise RuntimeError(f'Unexpected range response: {response.status}, {response.headers.get("Content-Range")}')
                    with partial.open('r+b',buffering=0) as file:
                        file.seek(start)
                        count=0
                        while count<end-start+1:
                            block=response.read(min(1024*1024,end-start+1-count))
                            if not block:
                                raise RuntimeError('Range stream ended early')
                            file.write(block)
                            count+=len(block)
                with LOCK:
                    state['completed'].append(start)
                    temp=state_path.with_suffix('.tmp')
                    temp.write_text(json.dumps(state))
                    temp.replace(state_path)
                return
            except Exception as exc:
                if attempt==4:
                    raise
                print(spec['filename'],'retry',start,repr(exc),flush=True)
                time.sleep(2+attempt*2)
    starts=list(range(prefix,spec['size'],CHUNK))
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures=[pool.submit(segment,start) for start in starts]
        for future in as_completed(futures):
            future.result()
    print(spec['filename'],'verifying SHA256',flush=True)
    digest=hashlib.sha256()
    with partial.open('rb') as file:
        for block in iter(lambda:file.read(8*1024*1024),b''):
            digest.update(block)
    if digest.hexdigest()!=spec['sha']:
        raise RuntimeError('SHA256 mismatch: '+spec['filename'])
    final.parent.mkdir(parents=True,exist_ok=True)
    partial.replace(final)
    state_path.unlink()
    print('VERIFIED_COMPLETE',final,flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(download,spec) for spec in SPECS]
        for future in as_completed(futures):
            future.result()
    print('ALL_DOWNLOADS_COMPLETE',flush=True)
