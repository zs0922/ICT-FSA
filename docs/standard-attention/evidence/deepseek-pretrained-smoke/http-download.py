from pathlib import Path
import concurrent.futures,requests,time,hashlib,shutil,os
ROOT=Path('/tmp/fsa-deepseek-hf-http');ROOT.mkdir(exist_ok=True)
REV='ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562'
SHA='58858233513d76b8703e72eed6ce16807b523328188e13329257fb9594462945'
SIZE=3554214621;CHUNK=16*1024*1024
URL=f'https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B/resolve/{REV}/model.safetensors'
parts=ROOT/'parts';parts.mkdir(exist_ok=True)
def fetch(i):
 start=i*CHUNK;end=min(SIZE,start+CHUNK)-1;p=parts/f'{i:04d}'
 if p.is_file() and p.stat().st_size==end-start+1:return
 for attempt in range(3):
  try:
   with requests.get(URL,headers={'Range':f'bytes={start}-{end}'},stream=True,timeout=(20,60)) as r:
    r.raise_for_status()
    if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{SIZE}':raise RuntimeError('unexpected HTTP range')
    n=0
    with (parts/f'{i:04d}.partial').open('wb') as f:
     for data in r.iter_content(1024*1024):
      n+=len(data)
      if n>end-start+1:raise RuntimeError('oversized response')
      f.write(data)
    if n!=end-start+1:raise RuntimeError('short range')
    (parts/f'{i:04d}.partial').rename(p)
    print('completed',i,'bytes',n,flush=True);return
  except Exception as e:
   print('retry',i,attempt,type(e).__name__,flush=True)
   if attempt==2:raise RuntimeError(f'chunk {i} failed') from None
   time.sleep(2)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(fetch,range((SIZE+CHUNK-1)//CHUNK)))
repo=ROOT/'hub/models--deepseek-ai--DeepSeek-R1-Distill-Qwen-1.5B';blobs=repo/'blobs';blobs.mkdir(parents=True,exist_ok=True)
p=blobs/(SHA+'.partial');h=hashlib.sha256()
with p.open('wb') as dst:
 for f in sorted(parts.glob('[0-9][0-9][0-9][0-9]')):
  with f.open('rb') as src:
   while data:=src.read(1024*1024):h.update(data);dst.write(data)
if p.stat().st_size!=SIZE or h.hexdigest()!=SHA:raise RuntimeError('assembled weight hash mismatch')
p.rename(blobs/SHA)
snapshot=repo/'snapshots'/REV;snapshot.mkdir(parents=True,exist_ok=True)
import json
metadata=json.loads(Path('/tmp/fsa-deepseek-snapshot-metadata-01.json').read_text())
assert metadata['sha']==REV
for info in metadata['siblings']:
 name=info['rfilename']
 if name not in ('config.json','generation_config.json','tokenizer.json','tokenizer_config.json'):continue
 r=requests.get(f'https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B/resolve/{REV}/{name}',timeout=(20,60));r.raise_for_status();data=r.content
 assert len(data)==info['size']
 assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==info['blobId']
 (snapshot/name).write_bytes(data)
(snapshot/'model.safetensors').symlink_to('../../blobs/'+SHA)
print('PASS: complete weight SHA256 verified',snapshot,flush=True)
