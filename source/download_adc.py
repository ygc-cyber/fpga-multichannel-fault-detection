"""Restore the exact public CSV inputs recorded in the frozen source manifest.

Run with the Python standard library. Existing files are accepted only when
their SHA256 matches. Each URL identifies the frozen Git commit, not main.
"""
from pathlib import Path
from urllib.request import urlopen
import concurrent.futures
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'data/raw'
manifest=json.loads((RAW/'source_manifest.json').read_text())

def restore(item):
    path=RAW/item['relative_path']
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256']:
        return {'path':item['relative_path'],'status':'verified existing'}
    body=urlopen(item['url'],timeout=120).read()
    actual=hashlib.sha256(body).hexdigest()
    if actual!=item['sha256']:
        raise ValueError('Downloaded hash does not match frozen source: '+item['relative_path'])
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(body)
    return {'path':item['relative_path'],'status':'downloaded and verified'}

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        result=list(pool.map(restore,manifest['selected']))
    print(json.dumps({'commit':manifest['commit'],'files':result},indent=2))
