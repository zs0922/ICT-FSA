from pathlib import Path
import concurrent.futures,requests,time,hashlib,shutil,os
ROOT=Path('/tmp/fsa-standard-hf-http');ROOT.mkdir(exist_ok=True)
REV='c1899de289a04d12100db370d81485cdf75e47ca'
SHA='f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b'
SIZE=1503300328;CHUNK=16*1024*1024
URL=f'https://huggingface.co/Qwen/Qwen3-0.6B/resolve/{REV}/model.safetensors'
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
repo=ROOT/'hub/models--Qwen--Qwen3-0.6B';blobs=repo/'blobs';blobs.mkdir(parents=True,exist_ok=True)
p=blobs/(SHA+'.partial');h=hashlib.sha256()
with p.open('wb') as dst:
 for f in sorted(parts.glob('[0-9][0-9][0-9][0-9]')):
  with f.open('rb') as src:
   while data:=src.read(1024*1024):h.update(data);dst.write(data)
if p.stat().st_size!=SIZE or h.hexdigest()!=SHA:raise RuntimeError('assembled weight hash mismatch')
p.rename(blobs/SHA)
snapshot=repo/'snapshots'/REV;snapshot.mkdir(parents=True,exist_ok=True)
old=Path('/tmp/fsa-standard-hf/hub/models--Qwen--Qwen3-0.6B/snapshots')/REV
for f in old.iterdir():
 if f.is_file() and f.suffix!='.safetensors':shutil.copy2(f,snapshot/f.name)
(snapshot/'model.safetensors').symlink_to('../../blobs/'+SHA)
print('PASS: complete weight SHA256 verified',snapshot,flush=True)
