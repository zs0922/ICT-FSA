"""Plan the finite remaining Llama matrix. Never opens the board or starts a run."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from plan_context_extension import exact_prompt, budget
from compare_prefix_model import prefix_budget
from run_pretrained_emulation import prompt_tokens, validate_snapshot


def make_entries(runtime,snapshot,bitstream,python,tokenizer,results,device,bdf,bit_sha):
    entries=[]
    workloads=[('decode32-out16',32,16,False),('chat45-out16',45,16,True),
               ('context256-out4',256,4,False),('context512-out4',512,4,False),
               ('context1024-out4',1024,4,False)]
    for name,length,outputs,chat in workloads:
        prompt='What is the capital of France? Answer briefly.' if chat else exact_prompt(tokenizer,length)
        ids=prompt_tokens(tokenizer,prompt,chat_template=chat).tolist()[0]
        if len(ids)!=length:raise ValueError('tokenizer/template input length changed: '+name)
        for mode in ('full','prefix'):
            out=results/(name+'-'+mode)
            command=[str(python),'-u',str(runtime/'examples/standard_attention/run_pretrained_fpga.py'),
                '--model','llama-instruct','--snapshot',str(snapshot),'--out',str(out),
                '--bitstream',str(bitstream),'--confirm-loaded-bit-sha256',bit_sha,
                '--exclusive-device-and-workspace','--device',device,'--bdf',bdf,
                '--workspace-base','0','--mmio-module',str(runtime/'generators/fsa/python/fsa/xdma_mmio.py'),
                '--prompt',prompt,'--new-tokens',str(outputs),'--threads','4']
            if chat:command.append('--chat-template')
            if mode=='prefix':command.append('--causal-prefix')
            entries.append(dict(name=name,mode=mode,model='llama-instruct',out=str(out),
                input_tokens=length,output_tokens=outputs,prompt=prompt,prompt_token_ids=ids,
                per_trajectory_budget=(prefix_budget if mode=='prefix' else budget)(length,outputs,32,layers=16,head_dim=64),
                command=command))
    return entries


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('runtime','snapshot','bitstream','results-root','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--python',type=Path,default=Path(sys.executable))
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    p.add_argument('--bit-sha256',required=True)
    a=p.parse_args()
    if a.out.exists():raise ValueError('plan output already exists')
    lock,_=validate_snapshot(a.snapshot,'llama-instruct')
    h=hashlib.sha256()
    with a.bitstream.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    if h.hexdigest()!=a.bit_sha256:raise ValueError('bitstream file hash mismatch')
    from transformers import AutoTokenizer
    tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
    # Resolving a venv's Python symlink would bypass its site-packages.
    entries=make_entries(a.runtime.resolve(),a.snapshot.resolve(),a.bitstream.resolve(),a.python.absolute(),
        tokenizer,a.results_root.resolve(),a.device,a.bdf,a.bit_sha256)
    source_hashes={str(f.relative_to(a.runtime)):hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted((a.runtime/'examples/standard_attention').glob('*.py'))}
    source_hashes['generators/fsa/python/fsa/xdma_mmio.py']=hashlib.sha256(
        (a.runtime/'generators/fsa/python/fsa/xdma_mmio.py').read_bytes()).hexdigest()
    manifest=dict(status='planned_not_executed',device_access=False,model_revision=lock['revision'],
        runtime=str(a.runtime.resolve()),runtime_source_hashes=source_hashes,entries=entries,
        prerequisite='independently accept current32/128 repeated matrix; execute serially; stop on fault or divergence',
        scope='longer decode and256/512/1024 contexts; fixed output counts, not EOS-aware generation or broad quality')
    with a.out.open('x') as f:json.dump(manifest,f,indent=2);f.write('\n')
    print('PLANNED: ten Llama runs; no board access')

if __name__=='__main__':main()
