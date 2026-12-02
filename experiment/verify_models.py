"""Verify downloaded weights against their publishers' Hugging Face LFS SHA256."""
from datetime import datetime,timezone
import argparse
import hashlib
import json
import msvcrt
from tempfile import NamedTemporaryFile
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent.parent
TARGETS={
 'bartowski/google_gemma-3-12b-it-GGUF':['google_gemma-3-12b-it-Q4_K_M.gguf','google_gemma-3-12b-it-Q8_0.gguf'],
 'bartowski/google_gemma-3-27b-it-GGUF':['google_gemma-3-27b-it-IQ3_M.gguf'],
}
results=[]
parser=argparse.ArgumentParser()
parser.add_argument('--only',choices=['12b-q4','12b-q8','27b-iq3'])
args=parser.parse_args()
only_filename={'12b-q4':'google_gemma-3-12b-it-Q4_K_M.gguf','12b-q8':'google_gemma-3-12b-it-Q8_0.gguf','27b-iq3':'google_gemma-3-27b-it-IQ3_M.gguf'}.get(args.only)
for repo,filenames in TARGETS.items():
    filenames=[filename for filename in filenames if only_filename is None or filename==only_filename]
    if not filenames:
        continue
    for filename in filenames:
        paths=list((ROOT/'huggingface'/'hub'/('models--'+repo.replace('/','--'))/'snapshots').glob('*/'+filename))
        if len(paths)!=1:
            raise RuntimeError('Expected exactly one completed file: '+filename)
        path=paths[0]
        revision=path.parent.name
        with urlopen(f'https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true',timeout=30) as response:
            metadata=json.load(response)
        if metadata['sha']!=revision:
            raise ValueError('Publisher revision does not match the local snapshot')
        remote=next(item for item in metadata['siblings'] if item['rfilename']==filename)['lfs']
        digest=hashlib.sha256()
        with path.open('rb') as file:
            for block in iter(lambda:file.read(8*1024*1024),b''):
                digest.update(block)
        verified=path.stat().st_size==remote['size'] and digest.hexdigest()==remote['sha256']
        record=dict(repo=repo,filename=filename,path=str(path),revision=path.parent.name,
                    verified_repository_revision=metadata['sha'],size_bytes=path.stat().st_size,
                    expected_sha256=remote['sha256'],actual_sha256=digest.hexdigest(),verified=verified,
                    checked_utc=datetime.now(timezone.utc).isoformat(),
                    verification_method='Full SHA256 against pinned publisher revision')
        results.append(record)
        print(filename, 'VERIFIED' if verified else 'FAILED',flush=True)
        if not verified:
            raise RuntimeError('Model integrity check failed')
manifest=ROOT/'experiment'/'model-integrity.json'
with manifest.with_suffix('.lock').open('a+b') as guard:
    guard.seek(0)
    msvcrt.locking(guard.fileno(),msvcrt.LK_LOCK,1)
    previous=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else []
    merged={(r['repo'],r['filename']):r for r in previous}
    merged.update({(r['repo'],r['filename']):r for r in results})
    with NamedTemporaryFile(dir=manifest.parent,mode='w',encoding='utf-8',delete=False) as staging:
        json.dump(list(merged.values()),staging,indent=2,ensure_ascii=False)
    Path(staging.name).replace(manifest)
print(manifest,flush=True)
