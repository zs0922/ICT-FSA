"""Serial workload expansion around the unchanged board runner; no reset/retry/programming."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

MODELS = {'qwen3':'c1899de289a04d12100db370d81485cdf75e47ca',
          'deepseek-qwen':'ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562'}

def exact_prompt(tokenizer, length):
    # Synthetic throughput workload, not a language-quality evaluation prompt.
    text = 'The sky is blue. The sun is bright. ' * 100
    ids = tokenizer(text, add_special_tokens=False)['input_ids']
    for n in range(max(1,length-8),length+8):
        candidate=tokenizer.decode(ids[:n], skip_special_tokens=False)
        if len(tokenizer(candidate)['input_ids'])==length:return candidate
    raise ValueError(f'cannot produce exactly {length} input tokens')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    p.add_argument('--bit-sha256',required=True);p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();a.runtime=a.runtime.resolve();a.out=a.out.resolve()
    from transformers import AutoTokenizer
    a.out.mkdir(parents=True,exist_ok=False)
    entries=[]
    for model,revision in MODELS.items():
        snapshot=a.runtime/'model-snapshots'/revision
        tokenizer=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
        for name,prompt,count in [('short-out16','The capital of France is',16),
                                  ('in32-out8',exact_prompt(tokenizer,32),8),
                                  ('in128-out8',exact_prompt(tokenizer,128),8)]:
            out=a.out/f'{model}-{name}'
            cmd=[sys.executable,'-u',str(a.runtime/'examples/standard_attention/run_pretrained_fpga.py'),
                 '--model',model,'--snapshot',str(snapshot),'--out',str(out),
                 '--bitstream',str(a.runtime/'bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit'),
                 '--confirm-loaded-bit-sha256',a.bit_sha256,'--exclusive-device-and-workspace',
                 '--device',a.device,'--bdf',a.bdf,'--workspace-base','0',
                 '--mmio-module',str(a.runtime/'generators/fsa/python/fsa/xdma_mmio.py'),
                 '--prompt',prompt,'--new-tokens',str(count),'--threads','4',
                 '--benchmark-pairs','10','--benchmark-warmups','3']
            entries.append({'model':model,'name':name,'input_tokens':len(tokenizer(prompt)['input_ids']),
                            'output_tokens':count,'prompt':prompt,'out':str(out),'command':cmd})
    manifest={'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'dry_run':a.dry_run,'entries':entries,'runner_sha256':hashlib.sha256((a.runtime/'examples/standard_attention/run_pretrained_fpga.py').read_bytes()).hexdigest(),
              'scope':'fixed generated-token count including tokens after EOS; no server queue/tokenization/model-load timing'}
    (a.out/'matrix.json').write_text(json.dumps(manifest,indent=2)+'\n')
    if a.dry_run:print('DRY RUN: token counts and commands saved; no device access');return
    with (a.out/'progress.jsonl').open('x') as progress, (a.out/'host-samples.jsonl').open('x') as host:
        for entry in entries:
            print('START',entry['model'],entry['name'],flush=True)
            start=time.monotonic()
            with Path(entry['out']+'.log').open('x') as log:
                job=subprocess.Popen(entry['command'],stdout=log,stderr=subprocess.STDOUT)
                while job.poll() is None:
                    status=Path(f'/proc/{job.pid}/status')
                    host.write(json.dumps({'time':time.time(),'case':entry['out'],'load':os.getloadavg(),
                        'process_status':status.read_text() if status.exists() else '',
                        'meminfo':Path('/proc/meminfo').read_text()})+'\n');host.flush()
                    try:job.wait(timeout=10)
                    except subprocess.TimeoutExpired:pass
            row={'model':entry['model'],'name':entry['name'],'exit_code':job.returncode,'wall_seconds':time.monotonic()-start}
            progress.write(json.dumps(row)+'\n');progress.flush();print(json.dumps(row),flush=True)
            if job.returncode:raise SystemExit('STOP: failed case preserved; no automatic reset/retry or next board job')
    (a.out/'completed.json').write_text(json.dumps({'status':'matrix_completed','cases':len(entries)})+'\n')
if __name__=='__main__':main()
