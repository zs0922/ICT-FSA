"""Capture one real Qwen head per layer (largest visible score range) for RTL replay."""
import argparse,json,hashlib,math
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from backend import AttentionBackend
from test_backend import EmulatedTransport
from transformers_adapter import TransformersAttentionAdapter

p=argparse.ArgumentParser();p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
if a.snapshot.name!='c1899de289a04d12100db370d81485cdf75e47ca':raise ValueError('wrong snapshot')
a.out.mkdir(parents=True,exist_ok=False);torch.set_num_threads(4)
backend=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
original=backend.grouped_attention
records=[]
def capture(q,k,v,**kwargs):
    assert q.shape[0]==1 and q.shape[2]==k.shape[2]==5 and kwargs['query_start']==0
    scores=q.float()@k.float().repeat_interleave(q.shape[1]//k.shape[1],1).transpose(-1,-2)/math.sqrt(q.shape[-1])
    keep=torch.arange(5)[None,:]<=torch.arange(5)[:,None]
    ranges=scores.masked_fill(~keep,-torch.inf).amax(-1)-scores.masked_fill(~keep,torch.inf).amin(-1)
    head=int(ranges.amax(-1).argmax());kh=head//(q.shape[1]//k.shape[1]);index=len(records)
    folder=a.out/f'case{index:02d}';folder.mkdir()
    hashes={}
    for name,x in (('q',q[0,head]),('k',k[0,kh]),('v',v[0,kh])):
        padded=torch.zeros(16,x.shape[-1],dtype=torch.float32);padded[:5]=x.float()
        data=padded.numpy().astype('<f4').tobytes();(folder/(name+'_input.bin')).write_bytes(data)
        hashes[name]=hashlib.sha256(data).hexdigest()
    records.append({'layer':index,'query_head':head,'kv_head':kh,'head_dim':q.shape[-1],
                    'query_end':5,'kv_length':5,'max_visible_score_range':float(ranges[0,head].max()),
                    'q_abs_max':float(q.abs().max()),'k_abs_max':float(k.abs().max()),'v_abs_max':float(v.abs().max()),'hashes':hashes})
    return original(q,k,v,**kwargs)
backend.grouped_attention=capture
model=AutoModelForCausalLM.from_pretrained(a.snapshot,local_files_only=True,torch_dtype=torch.float32,attn_implementation='eager').eval()
tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
tokens=tokenizer('The capital of France is',return_tensors='pt')['input_ids']
adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
with adapter,torch.inference_mode():model(tokens,use_cache=True)
assert len(records)==28
(a.out/'manifest.json').write_text(json.dumps({'revision':a.snapshot.name,'prompt_token_ids':tokens.tolist(),'policy':'post-RoPE FP16 QK FTZ, FP32 V; CPU-emulated preceding layers','fpga_calls':0,'cases':records},indent=2)+'\n')
print('PASS: captured 28 layer heads; maximum visible score range',max(x['max_visible_score_range'] for x in records))
