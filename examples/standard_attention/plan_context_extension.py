"""Generate exact-token context validation commands and traffic budgets; no device access."""
import argparse
import json
import math
from pathlib import Path
import sys

REVISIONS={'qwen3':('c1899de289a04d12100db370d81485cdf75e47ca',16),
           'deepseek-qwen':('ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562',12)}


def exact_prompt(tokenizer,length):
    text='The sky is blue. The sun is bright. '
    while len(tokenizer(text,add_special_tokens=False)['input_ids'])<length+16:text+=text
    ids=tokenizer(text,add_special_tokens=False)['input_ids']
    for n in range(max(1,length-8),length+8):
        prompt=tokenizer.decode(ids[:n],skip_special_tokens=False)
        if len(tokenizer(prompt)['input_ids'])==length:return prompt
    raise ValueError('cannot form requested exact-token input')


def budget(length,outputs,heads,*,layers=28,head_dim=128):
    if any(type(v) is not int or v <= 0 for v in (length,outputs,heads,layers,head_dim)):
        raise ValueError('positive integer workload dimensions required')
    if head_dim not in (16,64,128):raise ValueError('unsupported head dimension')
    qblocks=math.ceil(length/16)
    per_head=qblocks*qblocks+sum(math.ceil((length+i)/16) for i in range(1,outputs))
    tiles=layers*heads*per_head
    output_tiles=layers*heads*(qblocks+outputs-1)
    return dict(attention_calls=layers*outputs,tiles=tiles,upload_bytes=tiles*head_dim*128,
                download_bytes=output_tiles*head_dim*64,
                note='per FPGA trajectory, full-grid scheduler; teacher-forced plus free doubles traffic; not KV-cache allocation')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime',type=Path,required=True);p.add_argument('--results-root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--bit-sha256',required=True)
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    a=p.parse_args()
    from transformers import AutoTokenizer
    entries=[]
    for model,(revision,heads) in REVISIONS.items():
        snapshot=a.runtime/'model-snapshots'/revision
        tok=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
        for length in (256,512,1024):
            prompt=exact_prompt(tok,length);out=a.results_root/f'{model}-in{length}-out4'
            command=[sys.executable,'-u',str(a.runtime/'examples/standard_attention/run_pretrained_fpga.py'),
                     '--model',model,'--snapshot',str(snapshot),'--out',str(out),
                     '--bitstream',str(a.runtime/'bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit'),
                     '--confirm-loaded-bit-sha256',a.bit_sha256,'--exclusive-device-and-workspace',
                     '--device',a.device,'--bdf',a.bdf,'--workspace-base','0',
                     '--mmio-module',str(a.runtime/'generators/fsa/python/fsa/xdma_mmio.py'),
                     '--prompt',prompt,'--new-tokens','4','--threads','4']
            entries.append(dict(model=model,input_tokens=length,output_tokens=4,prompt=prompt,
                                prompt_token_ids=tok(prompt)['input_ids'],out=str(out),
                                per_trajectory_budget=budget(length,4,heads),command=command))
    manifest=dict(status='planned_not_executed',device_access=False,
                  scope='synthetic context correctness extension; no benchmark pairs, not broad language quality',
                  prerequisites='finish current board matrix and review it; execute serially and stop on any failure or numerical divergence; no reset/retry',entries=entries)
    with a.out.open('x') as f:json.dump(manifest,f,indent=2);f.write('\n')
    print('PLANNED: six exact-token cases; zero board access')

if __name__=='__main__':main()
